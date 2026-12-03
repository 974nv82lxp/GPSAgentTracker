from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
    status
)
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Geofence, GeofenceEvent, CompanyUser
from app.routers.company_auth import (
    require_company_user,
    require_company_roles
)
from app.security import require_same_origin
from app.schemas import (
    GeofenceCreate,
    GeofenceUpdate,
    GeofenceResponse,
    GeofenceEventResponse
)


router = APIRouter(
    prefix="/api/company/geofences",
    tags=["Company Geofences"]
)


def get_company_geofence(
    geofence_id: int,
    company_user: CompanyUser,
    db: Session
) -> Geofence:
    geofence = db.query(Geofence).filter(
        Geofence.id == geofence_id,
        Geofence.company_id == company_user.company_id
    ).first()

    if not geofence:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Geofence not found."
        )

    return geofence


@router.post(
    "",
    response_model=GeofenceResponse,
    status_code=status.HTTP_201_CREATED
)
def create_geofence(
    payload: GeofenceCreate,
    origin_check: None = Depends(require_same_origin),
    company_user: CompanyUser = Depends(
        require_company_roles("owner", "admin")
    ),
    db: Session = Depends(get_db)
):
    geofence = Geofence(
        company_id=company_user.company_id,
        name=payload.name,
        latitude=payload.latitude,
        longitude=payload.longitude,
        radius_meters=payload.radius_meters,
        is_active=payload.is_active
    )

    db.add(geofence)
    db.commit()
    db.refresh(geofence)

    return geofence


@router.get("", response_model=list[GeofenceResponse])
def list_geofences(
    company_user: CompanyUser = Depends(require_company_user),
    db: Session = Depends(get_db)
):
    return (
        db.query(Geofence)
        .filter(Geofence.company_id == company_user.company_id)
        .order_by(Geofence.id.desc())
        .all()
    )



@router.get(
    "/events",
    response_model=list[GeofenceEventResponse]
)
def list_geofence_events(
    limit: int = Query(default=100, ge=1, le=500),
    geofence_id: int | None = Query(default=None, ge=1),
    company_user: CompanyUser = Depends(require_company_user),
    db: Session = Depends(get_db)
):
    query = (
        db.query(GeofenceEvent)
        .join(
            Geofence,
            GeofenceEvent.geofence_id == Geofence.id
        )
        .filter(
            Geofence.company_id == company_user.company_id
        )
    )

    if geofence_id is not None:
        query = query.filter(
            GeofenceEvent.geofence_id == geofence_id
        )

    return (
        query
        .order_by(
            GeofenceEvent.recorded_at.desc(),
            GeofenceEvent.id.desc()
        )
        .limit(limit)
        .all()
    )
@router.get("/{geofence_id}", response_model=GeofenceResponse)
def get_geofence(
    geofence_id: int,
    company_user: CompanyUser = Depends(require_company_user),
    db: Session = Depends(get_db)
):
    return get_company_geofence(geofence_id, company_user, db)


@router.patch("/{geofence_id}", response_model=GeofenceResponse)
def update_geofence(
    geofence_id: int,
    payload: GeofenceUpdate,
    origin_check: None = Depends(require_same_origin),
    company_user: CompanyUser = Depends(
        require_company_roles("owner", "admin")
    ),
    db: Session = Depends(get_db)
):
    geofence = get_company_geofence(
        geofence_id,
        company_user,
        db
    )

    updates = payload.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one field must be provided."
        )

    if any(value is None for value in updates.values()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Geofence fields cannot be null."
        )

    for field, value in updates.items():
        setattr(geofence, field, value)

    db.commit()
    db.refresh(geofence)

    return geofence


@router.delete(
    "/{geofence_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_geofence(
    geofence_id: int,
    origin_check: None = Depends(require_same_origin),
    company_user: CompanyUser = Depends(
        require_company_roles("owner", "admin")
    ),
    db: Session = Depends(get_db)
):
    geofence = get_company_geofence(
        geofence_id,
        company_user,
        db
    )

    db.delete(geofence)
    db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)
