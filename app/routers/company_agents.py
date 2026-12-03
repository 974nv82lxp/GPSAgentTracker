import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Agent, Location, Message, CompanyUser
from app.routers.company_auth import (
    require_company_roles,
    require_company_user,
)
from app.security import require_same_origin
from app.routers.agents import hash_device_token
from app.schemas import (
    AgentCreate,
    AgentRegistrationResponse,
    AgentResponse,
    LocationResponse,
    MessageCreate,
    MessageResponse,
)

router = APIRouter(
    prefix="/api/company/agents",
    tags=["Company Agents"]
)


def get_company_agent(
    agent_code: str,
    company_user: CompanyUser,
    db: Session
) -> Agent:
    agent = db.query(Agent).filter(
        Agent.agent_code == agent_code,
        Agent.company_id == company_user.company_id
    ).first()

    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent not found."
        )

    return agent


@router.post(
    "",
    response_model=AgentRegistrationResponse,
    status_code=status.HTTP_201_CREATED
)
def register_company_agent(
    payload: AgentCreate,
    origin_check: None = Depends(require_same_origin),
    company_user: CompanyUser = Depends(
        require_company_roles("owner", "admin")
    ),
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
        device_token_hash=hash_device_token(device_token),
        company_id=company_user.company_id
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

    return AgentRegistrationResponse.model_validate({
        "id": agent.id,
        "agent_code": agent.agent_code,
        "name": agent.name,
        "status": agent.status,
        "created_at": agent.created_at,
        "last_seen": agent.last_seen,
        "device_token": device_token
    })



@router.post(
    "/{agent_code}/rotate-token",
    response_model=AgentRegistrationResponse
)
def rotate_company_agent_token(
    agent_code: str,
    origin_check: None = Depends(require_same_origin),
    company_user: CompanyUser = Depends(
        require_company_roles("owner", "admin")
    ),
    db: Session = Depends(get_db)
):
    agent = get_company_agent(agent_code, company_user, db)

    # Generate a new token and store only its SHA-256 hash.
    device_token = secrets.token_urlsafe(32)
    agent.device_token_hash = hash_device_token(device_token)

    db.commit()
    db.refresh(agent)

    # The plaintext token is returned only once.
    return AgentRegistrationResponse.model_validate({
        "id": agent.id,
        "agent_code": agent.agent_code,
        "name": agent.name,
        "status": agent.status,
        "created_at": agent.created_at,
        "last_seen": agent.last_seen,
        "device_token": device_token
    })


@router.get("", response_model=list[AgentResponse])
def list_company_agents(
    company_user: CompanyUser = Depends(require_company_user),
    db: Session = Depends(get_db)
):
    return (
        db.query(Agent)
        .filter(Agent.company_id == company_user.company_id)
        .order_by(Agent.id.desc())
        .all()
    )


@router.get("/{agent_code}", response_model=AgentResponse)
def get_company_agent_details(
    agent_code: str,
    company_user: CompanyUser = Depends(require_company_user),
    db: Session = Depends(get_db)
):
    return get_company_agent(agent_code, company_user, db)


@router.get(
    "/{agent_code}/locations",
    response_model=list[LocationResponse]
)
def get_company_agent_location_history(
    agent_code: str,
    limit: int = Query(default=100, ge=1, le=500),
    start: datetime | None = Query(default=None),
    end: datetime | None = Query(default=None),
    company_user: CompanyUser = Depends(require_company_user),
    db: Session = Depends(get_db)
):
    agent = get_company_agent(agent_code, company_user, db)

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
def send_company_agent_message(
    agent_code: str,
    payload: MessageCreate,
    origin_check: None = Depends(require_same_origin),
    company_user: CompanyUser = Depends(
        require_company_roles("owner", "admin")
    ),
    db: Session = Depends(get_db)
):
    agent = get_company_agent(agent_code, company_user, db)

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
def get_company_agent_messages(
    agent_code: str,
    limit: int = Query(default=50, ge=1, le=200),
    company_user: CompanyUser = Depends(require_company_user),
    db: Session = Depends(get_db)
):
    agent = get_company_agent(agent_code, company_user, db)

    return (
        db.query(Message)
        .filter(Message.agent_id == agent.id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(limit)
        .all()
    )
