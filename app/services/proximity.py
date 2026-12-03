from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import (
    Agent,
    Location,
    ProximityEvent,
    ProximityPairState,
)
from app.services.geofencing import distance_in_meters


PROXIMITY_RADIUS_METERS = 5.0
MAX_PROXIMITY_GPS_ACCURACY_METERS = 20.0
MAX_PROXIMITY_READING_AGE_SECONDS = 60


def _as_utc(value: datetime) -> datetime:
    """Normalize SQLite-naive and timezone-aware datetimes to UTC."""

    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def _is_fresh(location: Location, now: datetime) -> bool:
    """Require an accurate reading no older than 60 seconds."""

    if location.accuracy is None:
        return False

    if location.accuracy > MAX_PROXIMITY_GPS_ACCURACY_METERS:
        return False

    recorded_at = _as_utc(location.recorded_at)
    age = now - recorded_at

    # Permit the same five-minute future tolerance as the GPS endpoint.
    if age < timedelta(minutes=-5):
        return False

    return age <= timedelta(
        seconds=MAX_PROXIMITY_READING_AGE_SECONDS
    )


def record_proximity_transitions(
    db: Session,
    agent: Agent,
    location: Location,
    now: datetime,
) -> int:
    """
    Record proximity ENTER and EXIT transitions for agents in the same
    company.

    The caller owns the transaction. This function does not commit.

    Stale or inaccurate readings are ignored. They never cause an EXIT.
    """

    if agent.company_id is None:
        return 0

    now = _as_utc(now)

    if not _is_fresh(location, now):
        return 0

    other_agents = (
        db.query(Agent)
        .filter(
            Agent.company_id == agent.company_id,
            Agent.id != agent.id,
        )
        .all()
    )

    events_created = 0

    for other_agent in other_agents:
        # Always inspect the latest reading, including inaccurate readings.
        # An older accurate position must not replace a newer poor reading.
        other_location = (
            db.query(Location)
            .filter(Location.agent_id == other_agent.id)
            .order_by(
                Location.recorded_at.desc(),
                Location.id.desc(),
            )
            .first()
        )

        if other_location is None:
            continue

        if not _is_fresh(other_location, now):
            continue

        distance = distance_in_meters(
            location.latitude,
            location.longitude,
            other_location.latitude,
            other_location.longitude,
        )

        low_id, high_id = sorted((agent.id, other_agent.id))

        pair_state = (
            db.query(ProximityPairState)
            .filter(
                ProximityPairState.company_id == agent.company_id,
                ProximityPairState.agent_low_id == low_id,
                ProximityPairState.agent_high_id == high_id,
            )
            .first()
        )

        is_nearby = distance <= PROXIMITY_RADIUS_METERS

        if pair_state is None:
            # The first valid observation establishes the initial state.
            # If already inside five metres, this is an ENTER event.
            pair_state = ProximityPairState(
                company_id=agent.company_id,
                agent_low_id=low_id,
                agent_high_id=high_id,
                is_nearby=False,
                distance_meters=distance,
                updated_at=now,
            )
            db.add(pair_state)
            db.flush()

        was_nearby = pair_state.is_nearby

        pair_state.distance_meters = distance
        pair_state.updated_at = now
        pair_state.is_nearby = is_nearby

        if not was_nearby and is_nearby:
            event_type = "ENTER"
        elif was_nearby and not is_nearby:
            event_type = "EXIT"
        else:
            continue

        db.add(
            ProximityEvent(
                company_id=agent.company_id,
                agent_low_id=low_id,
                agent_high_id=high_id,
                trigger_agent_id=agent.id,
                location_id=location.id,
                event_type=event_type,
                distance_meters=distance,
                recorded_at=location.recorded_at,
            )
        )

        events_created += 1

    return events_created
