from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, aliased

from app.database import get_db
from app.models import Agent, ProximityEvent, CompanyUser
from app.routers.company_auth import require_company_user
from app.schemas import ProximityEventResponse


router = APIRouter(
    prefix="/api/company/proximity",
    tags=["Company Proximity"],
)


@router.get("/events/latest-id")
def get_latest_proximity_event_id(
    company_user: CompanyUser = Depends(require_company_user),
    db: Session = Depends(get_db),
):
    latest_id = (
        db.query(ProximityEvent.id)
        .filter(ProximityEvent.company_id == company_user.company_id)
        .order_by(ProximityEvent.id.desc())
        .limit(1)
        .scalar()
    )

    return {"latest_id": latest_id or 0}


@router.get(
    "/events",
    response_model=list[ProximityEventResponse],
)
def list_proximity_events(
    after_id: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    company_user: CompanyUser = Depends(require_company_user),
    db: Session = Depends(get_db),
):
    low_agent = aliased(Agent)
    high_agent = aliased(Agent)
    trigger_agent = aliased(Agent)

    rows = (
        db.query(
            ProximityEvent,
            low_agent.agent_code,
            low_agent.name,
            high_agent.agent_code,
            high_agent.name,
            trigger_agent.agent_code,
            trigger_agent.name,
        )
        .join(
            low_agent,
            ProximityEvent.agent_low_id == low_agent.id,
        )
        .join(
            high_agent,
            ProximityEvent.agent_high_id == high_agent.id,
        )
        .join(
            trigger_agent,
            ProximityEvent.trigger_agent_id == trigger_agent.id,
        )
        .filter(
            ProximityEvent.company_id == company_user.company_id,
            ProximityEvent.id > after_id,
        )
        .order_by(ProximityEvent.id.asc())
        .limit(limit)
        .all()
    )

    return [
        {
            "id": event.id,
            "event_type": event.event_type,
            "agent_low_code": low_code,
            "agent_low_name": low_name,
            "agent_high_code": high_code,
            "agent_high_name": high_name,
            "trigger_agent_code": trigger_code,
            "trigger_agent_name": trigger_name,
            "distance_meters": event.distance_meters,
            "recorded_at": event.recorded_at,
            "created_at": event.created_at,
        }
        for (
            event,
            low_code,
            low_name,
            high_code,
            high_name,
            trigger_code,
            trigger_name,
        ) in rows
    ]
