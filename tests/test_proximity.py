from datetime import datetime, timedelta, timezone

from app.models import (
    Agent,
    Company,
    Location,
    ProximityEvent,
    ProximityPairState,
)
from app.services.proximity import record_proximity_transitions


def create_company(db, name, slug):
    company = Company(
        name=name,
        slug=slug,
        status="active",
    )
    db.add(company)
    db.flush()
    return company


def create_agent(db, company, code):
    agent = Agent(
        company_id=company.id,
        agent_code=code,
        name=f"Agent {code}",
        status="online",
    )
    db.add(agent)
    db.flush()
    return agent


def create_location(
    db,
    agent,
    latitude,
    longitude,
    now,
    accuracy=5.0,
    age_seconds=0,
):
    location = Location(
        agent_id=agent.id,
        latitude=latitude,
        longitude=longitude,
        accuracy=accuracy,
        recorded_at=now - timedelta(seconds=age_seconds),
    )
    db.add(location)
    db.flush()
    return location


def test_enter_event_is_created_when_agents_are_within_five_metres(
    test_environment,
):
    _, SessionLocal = test_environment
    db = SessionLocal()

    try:
        now = datetime.now(timezone.utc)

        company = create_company(db, "Proximity Alpha", "proximity-alpha")
        agent_a = create_agent(db, company, "PROX-A")
        agent_b = create_agent(db, company, "PROX-B")

        create_location(db, agent_b, 59.913900, 10.752200, now)

        location_a = create_location(
            db,
            agent_a,
            59.913900,
            10.752230,
            now,
        )

        created = record_proximity_transitions(
            db,
            agent_a,
            location_a,
            now,
        )
        db.commit()

        events = db.query(ProximityEvent).all()
        states = db.query(ProximityPairState).all()

        assert created == 1
        assert len(events) == 1
        assert events[0].event_type == "ENTER"
        assert events[0].company_id == company.id
        assert events[0].distance_meters <= 5.0
        assert len(states) == 1
        assert states[0].is_nearby is True

    finally:
        db.close()


def test_repeated_nearby_readings_do_not_create_repeated_enter_events(
    test_environment,
):
    _, SessionLocal = test_environment
    db = SessionLocal()

    try:
        now = datetime.now(timezone.utc)

        company = create_company(db, "Proximity Repeat", "proximity-repeat")
        agent_a = create_agent(db, company, "REPEAT-A")
        agent_b = create_agent(db, company, "REPEAT-B")

        create_location(db, agent_b, 59.913900, 10.752200, now)

        first_location = create_location(
            db, agent_a, 59.913900, 10.752230, now
        )

        first_count = record_proximity_transitions(
            db, agent_a, first_location, now
        )
        db.commit()

        second_now = now + timedelta(seconds=5)
        second_location = create_location(
            db,
            agent_a,
            59.913900,
            10.752231,
            second_now,
        )

        second_count = record_proximity_transitions(
            db,
            agent_a,
            second_location,
            second_now,
        )
        db.commit()

        events = db.query(ProximityEvent).all()

        assert first_count == 1
        assert second_count == 0
        assert len(events) == 1
        assert events[0].event_type == "ENTER"

    finally:
        db.close()


def test_exit_and_reentry_create_new_transition_events(test_environment):
    _, SessionLocal = test_environment
    db = SessionLocal()

    try:
        now = datetime.now(timezone.utc)

        company = create_company(db, "Proximity Cycle", "proximity-cycle")
        agent_a = create_agent(db, company, "CYCLE-A")
        agent_b = create_agent(db, company, "CYCLE-B")

        create_location(db, agent_b, 59.913900, 10.752200, now)

        near_location = create_location(
            db, agent_a, 59.913900, 10.752230, now
        )
        enter_count = record_proximity_transitions(
            db, agent_a, near_location, now
        )
        db.commit()

        later = now + timedelta(seconds=5)
        far_location = create_location(
            db, agent_a, 59.913900, 10.752500, later
        )
        exit_count = record_proximity_transitions(
            db, agent_a, far_location, later
        )
        db.commit()

        later_again = later + timedelta(seconds=5)
        reentry_location = create_location(
            db, agent_a, 59.913900, 10.752230, later_again
        )
        reentry_count = record_proximity_transitions(
            db, agent_a, reentry_location, later_again
        )
        db.commit()

        events = (
            db.query(ProximityEvent)
            .order_by(ProximityEvent.id.asc())
            .all()
        )

        assert enter_count == 1
        assert exit_count == 1
        assert reentry_count == 1
        assert [event.event_type for event in events] == [
            "ENTER",
            "EXIT",
            "ENTER",
        ]

        state = db.query(ProximityPairState).one()
        assert state.is_nearby is True

    finally:
        db.close()


def test_stale_or_inaccurate_current_reading_is_ignored(test_environment):
    _, SessionLocal = test_environment
    db = SessionLocal()

    try:
        now = datetime.now(timezone.utc)

        company = create_company(db, "Proximity Quality", "proximity-quality")
        agent_a = create_agent(db, company, "QUALITY-A")
        agent_b = create_agent(db, company, "QUALITY-B")

        create_location(db, agent_b, 59.913900, 10.752200, now)

        stale_location = create_location(
            db,
            agent_a,
            59.913900,
            10.752230,
            now,
            age_seconds=61,
        )

        stale_count = record_proximity_transitions(
            db, agent_a, stale_location, now
        )

        inaccurate_location = create_location(
            db,
            agent_a,
            59.913900,
            10.752230,
            now,
            accuracy=20.1,
        )

        inaccurate_count = record_proximity_transitions(
            db, agent_a, inaccurate_location, now
        )
        db.commit()

        assert stale_count == 0
        assert inaccurate_count == 0
        assert db.query(ProximityEvent).count() == 0
        assert db.query(ProximityPairState).count() == 0

    finally:
        db.close()


def test_latest_inaccurate_other_reading_is_not_replaced_by_older_accurate_reading(
    test_environment,
):
    _, SessionLocal = test_environment
    db = SessionLocal()

    try:
        now = datetime.now(timezone.utc)

        company = create_company(db, "Proximity Latest", "proximity-latest")
        agent_a = create_agent(db, company, "LATEST-A")
        agent_b = create_agent(db, company, "LATEST-B")

        create_location(
            db,
            agent_b,
            59.913900,
            10.752200,
            now,
            accuracy=5.0,
            age_seconds=5,
        )

        # This is the newest reading and must be used for the quality check.
        create_location(
            db,
            agent_b,
            59.913900,
            10.752200,
            now,
            accuracy=25.0,
        )

        location_a = create_location(
            db, agent_a, 59.913900, 10.752230, now
        )

        created = record_proximity_transitions(
            db, agent_a, location_a, now
        )
        db.commit()

        assert created == 0
        assert db.query(ProximityEvent).count() == 0
        assert db.query(ProximityPairState).count() == 0

    finally:
        db.close()


def test_agents_from_different_companies_are_never_compared(test_environment):
    _, SessionLocal = test_environment
    db = SessionLocal()

    try:
        now = datetime.now(timezone.utc)

        company_a = create_company(db, "Proximity Tenant A", "proximity-tenant-a")
        company_b = create_company(db, "Proximity Tenant B", "proximity-tenant-b")

        agent_a = create_agent(db, company_a, "TENANT-A")
        agent_b = create_agent(db, company_b, "TENANT-B")

        create_location(db, agent_b, 59.913900, 10.752200, now)

        location_a = create_location(
            db, agent_a, 59.913900, 10.752230, now
        )

        created = record_proximity_transitions(
            db, agent_a, location_a, now
        )
        db.commit()

        assert created == 0
        assert db.query(ProximityEvent).count() == 0
        assert db.query(ProximityPairState).count() == 0

    finally:
        db.close()
from uuid import uuid4


PROXIMITY_API_PASSWORD = "Strong-Company-Password-2026"


def register_proximity_api_company(client, company_name, email):
    return client.post(
        "/api/company-auth/register",
        json={
            "company_name": company_name,
            "email": email,
            "password": PROXIMITY_API_PASSWORD,
        },
    )


def login_proximity_api_company(client, email):
    return client.post(
        "/api/company-auth/login",
        json={
            "email": email,
            "password": PROXIMITY_API_PASSWORD,
        },
    )


def create_proximity_api_agent(client, agent_code):
    return client.post(
        "/api/company/agents",
        json={
            "agent_code": agent_code,
            "name": f"Proximity API Agent {agent_code}",
        },
    )


def upload_proximity_api_location(
    client,
    agent,
    latitude,
    longitude,
    recorded_at,
):
    return client.post(
        f"/api/agents/{agent['agent_code']}/locations",
        headers={
            "Authorization": f"Bearer {agent['device_token']}",
        },
        json={
            "client_request_id": str(uuid4()),
            "latitude": latitude,
            "longitude": longitude,
            "accuracy": 5.0,
            "recorded_at": recorded_at.isoformat(),
        },
    )


def test_gps_api_creates_one_enter_event_and_suppresses_duplicates(
    test_environment,
):
    client, SessionLocal = test_environment

    try:
        email = "proximity-api-owner@example.com"

        registration = register_proximity_api_company(
            client,
            "Proximity API Company",
            email,
        )
        assert registration.status_code == 201, registration.text

        login = login_proximity_api_company(client, email)
        assert login.status_code == 200, login.text

        agent_a_response = create_proximity_api_agent(
            client, "PROX-API-A"
        )
        agent_b_response = create_proximity_api_agent(
            client, "PROX-API-B"
        )

        assert agent_a_response.status_code == 201, agent_a_response.text
        assert agent_b_response.status_code == 201, agent_b_response.text

        agent_a = agent_a_response.json()
        agent_b = agent_b_response.json()

        now = datetime.now(timezone.utc)

        # First agent reports its position. No other reading exists yet.
        first_upload = upload_proximity_api_location(
            client,
            agent_a,
            59.913900,
            10.752200,
            now,
        )
        assert first_upload.status_code == 201, first_upload.text

        # Second agent reports approximately 1.7 metres away.
        second_upload = upload_proximity_api_location(
            client,
            agent_b,
            59.913900,
            10.752230,
            now + timedelta(seconds=1),
        )
        assert second_upload.status_code == 201, second_upload.text

        # A repeated nearby reading must not create another ENTER event.
        repeated_upload = upload_proximity_api_location(
            client,
            agent_b,
            59.913900,
            10.752231,
            now + timedelta(seconds=2),
        )
        assert repeated_upload.status_code == 201, repeated_upload.text

        db = SessionLocal()
        try:
            events = db.query(ProximityEvent).all()

            assert len(events) == 1
            assert events[0].event_type == "ENTER"
            assert events[0].distance_meters <= 5.0

            state = db.query(ProximityPairState).one()
            assert state.is_nearby is True
        finally:
            db.close()

    finally:
        client.close()


def test_gps_api_does_not_compare_agents_from_different_companies(
    test_environment,
):
    client, SessionLocal = test_environment

    try:
        email_a = "proximity-tenant-a@example.com"
        email_b = "proximity-tenant-b@example.com"

        registration_a = register_proximity_api_company(
            client,
            "Proximity API Tenant A",
            email_a,
        )
        assert registration_a.status_code == 201, registration_a.text
        assert login_proximity_api_company(client, email_a).status_code == 200

        agent_a_response = create_proximity_api_agent(
            client, "PROX-TENANT-A"
        )
        assert agent_a_response.status_code == 201, agent_a_response.text
        agent_a = agent_a_response.json()

        registration_b = register_proximity_api_company(
            client,
            "Proximity API Tenant B",
            email_b,
        )
        assert registration_b.status_code == 201, registration_b.text
        assert login_proximity_api_company(client, email_b).status_code == 200

        agent_b_response = create_proximity_api_agent(
            client, "PROX-TENANT-B"
        )
        assert agent_b_response.status_code == 201, agent_b_response.text
        agent_b = agent_b_response.json()

        now = datetime.now(timezone.utc)

        upload_a = upload_proximity_api_location(
            client,
            agent_a,
            59.913900,
            10.752200,
            now,
        )
        assert upload_a.status_code == 201, upload_a.text

        upload_b = upload_proximity_api_location(
            client,
            agent_b,
            59.913900,
            10.752230,
            now + timedelta(seconds=1),
        )
        assert upload_b.status_code == 201, upload_b.text

        db = SessionLocal()
        try:
            assert db.query(ProximityEvent).count() == 0
            assert db.query(ProximityPairState).count() == 0
        finally:
            db.close()

    finally:
        client.close()
from uuid import uuid4


PROXIMITY_API_PASSWORD = "Strong-Company-Password-2026"


def register_proximity_api_company(client, company_name, email):
    return client.post(
        "/api/company-auth/register",
        json={
            "company_name": company_name,
            "email": email,
            "password": PROXIMITY_API_PASSWORD,
        },
    )


def login_proximity_api_company(client, email):
    return client.post(
        "/api/company-auth/login",
        json={
            "email": email,
            "password": PROXIMITY_API_PASSWORD,
        },
    )


def create_proximity_api_agent(client, agent_code):
    return client.post(
        "/api/company/agents",
        json={
            "agent_code": agent_code,
            "name": f"Proximity API Agent {agent_code}",
        },
    )


def upload_proximity_api_location(
    client,
    agent,
    latitude,
    longitude,
    recorded_at,
):
    return client.post(
        f"/api/agents/{agent['agent_code']}/locations",
        headers={
            "Authorization": f"Bearer {agent['device_token']}",
        },
        json={
            "client_request_id": str(uuid4()),
            "latitude": latitude,
            "longitude": longitude,
            "accuracy": 5.0,
            "recorded_at": recorded_at.isoformat(),
        },
    )


def test_gps_api_creates_one_enter_event_and_suppresses_duplicates(
    test_environment,
):
    client, SessionLocal = test_environment

    try:
        email = "proximity-api-owner@example.com"

        registration = register_proximity_api_company(
            client,
            "Proximity API Company",
            email,
        )
        assert registration.status_code == 201, registration.text

        login = login_proximity_api_company(client, email)
        assert login.status_code == 200, login.text

        agent_a_response = create_proximity_api_agent(
            client, "PROX-API-A"
        )
        agent_b_response = create_proximity_api_agent(
            client, "PROX-API-B"
        )

        assert agent_a_response.status_code == 201, agent_a_response.text
        assert agent_b_response.status_code == 201, agent_b_response.text

        agent_a = agent_a_response.json()
        agent_b = agent_b_response.json()

        now = datetime.now(timezone.utc)

        # First agent reports its position. No other reading exists yet.
        first_upload = upload_proximity_api_location(
            client,
            agent_a,
            59.913900,
            10.752200,
            now,
        )
        assert first_upload.status_code == 201, first_upload.text

        # Second agent reports approximately 1.7 metres away.
        second_upload = upload_proximity_api_location(
            client,
            agent_b,
            59.913900,
            10.752230,
            now + timedelta(seconds=1),
        )
        assert second_upload.status_code == 201, second_upload.text

        # A repeated nearby reading must not create another ENTER event.
        repeated_upload = upload_proximity_api_location(
            client,
            agent_b,
            59.913900,
            10.752231,
            now + timedelta(seconds=2),
        )
        assert repeated_upload.status_code == 201, repeated_upload.text

        db = SessionLocal()
        try:
            events = db.query(ProximityEvent).all()

            assert len(events) == 1
            assert events[0].event_type == "ENTER"
            assert events[0].distance_meters <= 5.0

            state = db.query(ProximityPairState).one()
            assert state.is_nearby is True
        finally:
            db.close()

    finally:
        client.close()


def test_gps_api_does_not_compare_agents_from_different_companies(
    test_environment,
):
    client, SessionLocal = test_environment

    try:
        email_a = "proximity-tenant-a@example.com"
        email_b = "proximity-tenant-b@example.com"

        registration_a = register_proximity_api_company(
            client,
            "Proximity API Tenant A",
            email_a,
        )
        assert registration_a.status_code == 201, registration_a.text
        assert login_proximity_api_company(client, email_a).status_code == 200

        agent_a_response = create_proximity_api_agent(
            client, "PROX-TENANT-A"
        )
        assert agent_a_response.status_code == 201, agent_a_response.text
        agent_a = agent_a_response.json()

        registration_b = register_proximity_api_company(
            client,
            "Proximity API Tenant B",
            email_b,
        )
        assert registration_b.status_code == 201, registration_b.text
        assert login_proximity_api_company(client, email_b).status_code == 200

        agent_b_response = create_proximity_api_agent(
            client, "PROX-TENANT-B"
        )
        assert agent_b_response.status_code == 201, agent_b_response.text
        agent_b = agent_b_response.json()

        now = datetime.now(timezone.utc)

        upload_a = upload_proximity_api_location(
            client,
            agent_a,
            59.913900,
            10.752200,
            now,
        )
        assert upload_a.status_code == 201, upload_a.text

        upload_b = upload_proximity_api_location(
            client,
            agent_b,
            59.913900,
            10.752230,
            now + timedelta(seconds=1),
        )
        assert upload_b.status_code == 201, upload_b.text

        db = SessionLocal()
        try:
            assert db.query(ProximityEvent).count() == 0
            assert db.query(ProximityPairState).count() == 0
        finally:
            db.close()

    finally:
        client.close()


def test_proximity_event_feed_authentication_cursor_and_company_isolation(
    test_environment,
):
    client, SessionLocal = test_environment

    try:
        # The feed must not be accessible without company authentication.
        unauthorized = client.get("/api/company/proximity/events")
        assert unauthorized.status_code == 401

        unauthorized_latest = client.get(
            "/api/company/proximity/events/latest-id"
        )
        assert unauthorized_latest.status_code == 401

        email_a = "proximity-feed-a@example.com"
        registration_a = register_proximity_api_company(
            client,
            "Proximity Feed Company A",
            email_a,
        )
        assert registration_a.status_code == 201, registration_a.text

        login_a = login_proximity_api_company(client, email_a)
        assert login_a.status_code == 200, login_a.text

        agent_a_response = create_proximity_api_agent(
            client, "PROX-FEED-A"
        )
        agent_b_response = create_proximity_api_agent(
            client, "PROX-FEED-B"
        )

        assert agent_a_response.status_code == 201, agent_a_response.text
        assert agent_b_response.status_code == 201, agent_b_response.text

        agent_a = agent_a_response.json()
        agent_b = agent_b_response.json()

        now = datetime.now(timezone.utc)

        # First reading establishes agent A's position.
        upload_a = upload_proximity_api_location(
            client,
            agent_a,
            59.913900,
            10.752200,
            now,
        )
        assert upload_a.status_code == 201, upload_a.text

        # ENTER: agent B reports within five metres.
        enter_upload = upload_proximity_api_location(
            client,
            agent_b,
            59.913900,
            10.752230,
            now + timedelta(seconds=1),
        )
        assert enter_upload.status_code == 201, enter_upload.text

        # EXIT: agent B moves well outside the proximity radius.
        exit_upload = upload_proximity_api_location(
            client,
            agent_b,
            59.914500,
            10.752800,
            now + timedelta(seconds=2),
        )
        assert exit_upload.status_code == 201, exit_upload.text

        # ENTER again: a new entry must create a new event.
        reenter_upload = upload_proximity_api_location(
            client,
            agent_b,
            59.913900,
            10.752231,
            now + timedelta(seconds=3),
        )
        assert reenter_upload.status_code == 201, reenter_upload.text

        # Read all events for company A.
        feed_response = client.get(
            "/api/company/proximity/events",
            params={"after_id": 0, "limit": 100},
        )
        assert feed_response.status_code == 200, feed_response.text

        events = feed_response.json()
        assert len(events) == 3

        # Events must be returned in ascending ID order.
        event_ids = [event["id"] for event in events]
        assert event_ids == sorted(event_ids)
        assert len(set(event_ids)) == 3

        assert [event["event_type"] for event in events] == [
            "ENTER",
            "EXIT",
            "ENTER",
        ]

        # Verify the event contains both agents and the triggering agent.
        first_event = events[0]
        assert first_event["agent_low_code"] == "PROX-FEED-A"
        assert first_event["agent_low_name"] == "Proximity API Agent PROX-FEED-A"
        assert first_event["agent_high_code"] == "PROX-FEED-B"
        assert first_event["agent_high_name"] == "Proximity API Agent PROX-FEED-B"
        assert first_event["trigger_agent_code"] == "PROX-FEED-B"
        assert first_event["trigger_agent_name"] == "Proximity API Agent PROX-FEED-B"
        assert first_event["distance_meters"] <= 5.0
        assert first_event["recorded_at"]
        assert first_event["created_at"]

        # The latest-ID endpoint must return this company's newest event.
        latest_response = client.get(
            "/api/company/proximity/events/latest-id"
        )
        assert latest_response.status_code == 200, latest_response.text
        assert latest_response.json()["latest_id"] == event_ids[-1]

        # Incremental polling must return only events after the cursor.
        cursor_response = client.get(
            "/api/company/proximity/events",
            params={"after_id": event_ids[0], "limit": 100},
        )
        assert cursor_response.status_code == 200, cursor_response.text

        cursor_events = cursor_response.json()
        assert [event["id"] for event in cursor_events] == event_ids[1:]

        # A different company must not see company A's events or cursor.
        email_b = "proximity-feed-b@example.com"
        registration_b = register_proximity_api_company(
            client,
            "Proximity Feed Company B",
            email_b,
        )
        assert registration_b.status_code == 201, registration_b.text

        login_b = login_proximity_api_company(client, email_b)
        assert login_b.status_code == 200, login_b.text

        company_b_feed = client.get(
            "/api/company/proximity/events"
        )
        assert company_b_feed.status_code == 200, company_b_feed.text
        assert company_b_feed.json() == []

        company_b_latest = client.get(
            "/api/company/proximity/events/latest-id"
        )
        assert company_b_latest.status_code == 200, company_b_latest.text
        assert company_b_latest.json()["latest_id"] == 0

    finally:
        client.close()
