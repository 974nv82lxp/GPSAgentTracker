import math

from sqlalchemy.orm import Session

from app.models import Agent, Geofence, GeofenceEvent, Location


EARTH_RADIUS_METERS = 6_371_000
MAX_GPS_ACCURACY_METERS = 100


def distance_in_meters(
    latitude_a: float,
    longitude_a: float,
    latitude_b: float,
    longitude_b: float
) -> float:
    """Calculate the great-circle distance between two GPS coordinates."""

    lat_a = math.radians(latitude_a)
    lat_b = math.radians(latitude_b)

    delta_lat = math.radians(latitude_b - latitude_a)
    delta_lon = math.radians(longitude_b - longitude_a)

    haversine = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat_a)
        * math.cos(lat_b)
        * math.sin(delta_lon / 2) ** 2
    )

    central_angle = 2 * math.atan2(
        math.sqrt(haversine),
        math.sqrt(max(0.0, 1.0 - haversine))
    )

    return EARTH_RADIUS_METERS * central_angle


def is_inside_geofence(
    location: Location,
    geofence: Geofence
) -> bool:
    """Return whether a GPS location is inside a circular geofence."""

    distance = distance_in_meters(
        location.latitude,
        location.longitude,
        geofence.latitude,
        geofence.longitude
    )

    return distance <= geofence.radius_meters


def record_geofence_transitions(
    db: Session,
    agent: Agent,
    previous_location: Location | None,
    location: Location
) -> int:
    """
    Add ENTER and EXIT events for active geofences belonging to the agent's
    company.

    The caller owns the transaction. This function does not commit.
    """

    if agent.company_id is None:
        return 0

    if (
        location.accuracy is not None
        and location.accuracy > MAX_GPS_ACCURACY_METERS
    ):
        return 0

    # The first accurate location establishes the initial state.
    # It does not generate an ENTER event.
    if previous_location is None:
        return 0

    geofences = (
        db.query(Geofence)
        .filter(
            Geofence.company_id == agent.company_id,
            Geofence.is_active.is_(True)
        )
        .all()
    )

    events_created = 0

    for geofence in geofences:
        was_inside = is_inside_geofence(
            previous_location,
            geofence
        )

        is_inside = is_inside_geofence(
            location,
            geofence
        )

        if not was_inside and is_inside:
            event_type = "ENTER"
        elif was_inside and not is_inside:
            event_type = "EXIT"
        else:
            continue

        db.add(
            GeofenceEvent(
                geofence_id=geofence.id,
                agent_id=agent.id,
                location_id=location.id,
                event_type=event_type,
                recorded_at=location.recorded_at
            )
        )

        events_created += 1

    return events_created