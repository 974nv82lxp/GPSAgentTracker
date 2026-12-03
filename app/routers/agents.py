import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Response,
    status
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Agent, Location, Message
from app.services.geofencing import (
    MAX_GPS_ACCURACY_METERS,
    record_geofence_transitions,
)
from app.services.proximity import record_proximity_transitions
from app.routers.auth import require_admin
from app.schemas import (
    AgentCreate,
    AgentRegistrationResponse,
    AgentResponse,
    LocationCreate,
    LocationResponse,
    MessageCreate,
    MessageResponse,
)


router = APIRouter(prefix="/api/agents", tags=["Agents"])


def hash_device_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def authenticate_agent(agent: Agent, authorization: str | None):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Device authentication required.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    token = authorization[7:].strip()

    if not token or not agent.device_token_hash:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or unprovisioned device token.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    supplied_hash = hash_device_token(token)

    if not hmac.compare_digest(
        supplied_hash,
        agent.device_token_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid device token.",
            headers={"WWW-Authenticate": "Bearer"}
        )


@router.post(
    "",
    response_model=AgentRegistrationResponse,
    status_code=status.HTTP_201_CREATED
)
def register_agent(
    payload: AgentCreate,
    admin_session=Depends(require_admin),
    db: Session = Depends(get_db)
):
    existing = db.query(Agent).filter(
        Agent.agent_code == payload.agent_code
    ).first()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An agent with this code already exists."
        )

    device_token = secrets.token_urlsafe(32)

    agent = Agent(
        agent_code=payload.agent_code,
        name=payload.name,
        status="offline",
        device_token_hash=hash_device_token(device_token)
    )

    db.add(agent)

    try:
        db.commit()
        db.refresh(agent)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An agent with this code already exists."
        )

    response = AgentRegistrationResponse.model_validate({
        "id": agent.id,
        "agent_code": agent.agent_code,
        "name": agent.name,
        "status": agent.status,
        "created_at": agent.created_at,
        "last_seen": agent.last_seen,
        "device_token": device_token
    })

    return response


@router.get("", response_model=list[AgentResponse])
def list_agents(
    admin_session=Depends(require_admin),
    db: Session = Depends(get_db)
):
    return db.query(Agent).order_by(Agent.id.desc()).all()


@router.get("/{agent_code}", response_model=AgentResponse)
def get_agent(
    agent_code: str,
    admin_session=Depends(require_admin),
    db: Session = Depends(get_db)
):
    agent = db.query(Agent).filter(
        Agent.agent_code == agent_code
    ).first()

    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found."
        )

    return agent


@router.post(
    "/{agent_code}/locations",
    response_model=LocationResponse,
    status_code=status.HTTP_201_CREATED
)
def report_location(
    agent_code: str,
    payload: LocationCreate,
    response: Response,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db)
):
    agent = db.query(Agent).filter(
        Agent.agent_code == agent_code
    ).first()

    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found."
        )

    authenticate_agent(agent, authorization)

    now = datetime.now(timezone.utc)
    recorded_at = payload.recorded_at or now

    # Treat timestamps without timezone information as UTC.
    if recorded_at.tzinfo is None:
        recorded_at = recorded_at.replace(tzinfo=timezone.utc)

    # Reject timestamps more than five minutes ahead.
    if recorded_at > now + timedelta(minutes=5):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="GPS timestamp cannot be more than five minutes in the future."
        )

    request_id = (
        str(payload.client_request_id)
        if payload.client_request_id is not None
        else None
    )

    # Return the original record when this request was already processed.
    if request_id is not None:
        existing_location = db.query(Location).filter(
            Location.agent_id == agent.id,
            Location.client_request_id == request_id
        ).first()

        if existing_location:
            response.status_code = status.HTTP_200_OK
            return existing_location

    # Find the latest previously stored reading, including inaccurate
    # readings, so older uploads cannot generate stale transitions.
    latest_location = (
        db.query(Location)
        .filter(Location.agent_id == agent.id)
        .order_by(
            Location.recorded_at.desc(),
            Location.id.desc()
        )
        .first()
    )

    is_newer_reading = True

    if latest_location is not None:
        latest_recorded_at = latest_location.recorded_at

        # SQLite may return timezone-naive datetimes.
        if latest_recorded_at.tzinfo is None:
            latest_recorded_at = latest_recorded_at.replace(
                tzinfo=timezone.utc
            )

        is_newer_reading = recorded_at >= latest_recorded_at

    previous_accurate_location = None

    if (
        agent.company_id is not None
        and is_newer_reading
        and (
            payload.accuracy is None
            or payload.accuracy <= MAX_GPS_ACCURACY_METERS
        )
    ):
        # An inaccurate reading must not become the previous position
        # used for the next geofence transition.
        previous_accurate_location = (
            db.query(Location)
            .filter(
                Location.agent_id == agent.id,
                Location.recorded_at <= recorded_at,
                (
                    (Location.accuracy.is_(None))
                    | (
                        Location.accuracy
                        <= MAX_GPS_ACCURACY_METERS
                    )
                )
            )
            .order_by(
                Location.recorded_at.desc(),
                Location.id.desc()
            )
            .first()
        )

    location = Location(
        agent_id=agent.id,
        latitude=payload.latitude,
        longitude=payload.longitude,
        accuracy=payload.accuracy,
        speed=payload.speed,
        heading=payload.heading,
        client_request_id=request_id,
        recorded_at=recorded_at
    )

    agent.status = "online"
    agent.last_seen = now

    db.add(location)

    try:
        # Insert the location inside the current transaction so it receives
        # an ID before geofence events are created.
        db.flush()

        if agent.company_id is not None and is_newer_reading:
            record_geofence_transitions(
                db=db,
                agent=agent,
                previous_location=previous_accurate_location,
                location=location
            )

            record_proximity_transitions(
                db=db,
                agent=agent,
                location=location,
                now=now,
            )

        # Location, geofence and proximity events are committed together.
        db.commit()

    except IntegrityError:
        db.rollback()

        # Another simultaneous request may have inserted this UUID first.
        if request_id is not None:
            existing_location = db.query(Location).filter(
                Location.agent_id == agent.id,
                Location.client_request_id == request_id
            ).first()

            if existing_location:
                response.status_code = status.HTTP_200_OK
                return existing_location

        raise

    db.refresh(location)

    return location
@router.get(
    "/{agent_code}/locations",
    response_model=list[LocationResponse]
)
def get_location_history(
    agent_code: str,
    limit: int = Query(default=100, ge=1, le=500),
    start: datetime | None = Query(default=None),
    end: datetime | None = Query(default=None),
    admin_session=Depends(require_admin),
    db: Session = Depends(get_db)
):
    agent = db.query(Agent).filter(
        Agent.agent_code == agent_code
    ).first()

    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found."
        )

    # Database timestamps are stored as UTC without timezone information.
    start_utc = None
    end_utc = None

    if start is not None:
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)

        start_utc = start.astimezone(timezone.utc).replace(tzinfo=None)

    if end is not None:
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)

        end_utc = end.astimezone(timezone.utc).replace(tzinfo=None)

    if start_utc is not None and end_utc is not None and start_utc > end_utc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Start time must be earlier than or equal to end time."
        )

    query = db.query(Location).filter(
        Location.agent_id == agent.id
    )

    if start_utc is not None:
        query = query.filter(Location.recorded_at >= start_utc)

    if end_utc is not None:
        query = query.filter(Location.recorded_at <= end_utc)

    return (
        query
        .order_by(Location.recorded_at.desc(), Location.id.desc())
        .limit(limit)
        .all()
    )

@router.post(
    "/{agent_code}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED
)
def send_agent_message(
    agent_code: str,
    payload: MessageCreate,
    admin_session=Depends(require_admin),
    db: Session = Depends(get_db)
):
    agent = db.query(Agent).filter(
        Agent.agent_code == agent_code
    ).first()

    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found."
        )

    message = Message(
        agent_id=agent.id,
        body=payload.body,
        status="pending"
    )

    db.add(message)
    db.commit()
    db.refresh(message)

    return message


@router.get(
    "/{agent_code}/messages",
    response_model=list[MessageResponse]
)
def get_agent_messages(
    agent_code: str,
    limit: int = Query(default=50, ge=1, le=200),
    admin_session=Depends(require_admin),
    db: Session = Depends(get_db)
):
    agent = db.query(Agent).filter(
        Agent.agent_code == agent_code
    ).first()

    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found."
        )

    return (
        db.query(Message)
        .filter(Message.agent_id == agent.id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(limit)
        .all()
    )


@router.get(
    "/{agent_code}/messages/pending",
    response_model=list[MessageResponse]
)
def get_pending_agent_messages(
    agent_code: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db)
):
    agent = db.query(Agent).filter(
        Agent.agent_code == agent_code
    ).first()

    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found."
        )

    # Authenticate the device against this exact agent.
    authenticate_agent(agent, authorization)

    messages = (
        db.query(Message)
        .filter(
            Message.agent_id == agent.id,
            Message.status == "pending"
        )
        .order_by(Message.created_at.asc(), Message.id.asc())
        .all()
    )

    if messages:
        # SQLite stores these timestamps as UTC without timezone information.
        delivered_at = datetime.now(timezone.utc).replace(tzinfo=None)

        for message in messages:
            message.status = "delivered"
            message.delivered_at = delivered_at

        db.commit()

        for message in messages:
            db.refresh(message)

    return messages
