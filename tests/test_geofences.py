import pytest

from app.models import CompanyUser


PASSWORD = "  Strong-Company-Password-2026  "


def register_company(client, company_name, email):
    return client.post(
        "/api/company-auth/register",
        json={
            "company_name": company_name,
            "email": email,
            "password": PASSWORD,
        },
    )


def login_company(client, email):
    return client.post(
        "/api/company-auth/login",
        json={
            "email": email,
            "password": PASSWORD,
        },
    )


def create_geofence(client, name="Main Office"):
    return client.post(
        "/api/company/geofences",
        json={
            "name": name,
            "latitude": 59.9139,
            "longitude": 10.7522,
            "radius_meters": 250,
            "is_active": True,
        },
    )


def test_geofence_requires_company_authentication(test_environment):
    client, _ = test_environment

    try:
        response = client.get("/api/company/geofences")
        assert response.status_code == 401
    finally:
        client.close()


def test_owner_can_create_list_get_update_and_delete_geofence(
    test_environment
):
    client, _ = test_environment

    try:
        registration = register_company(
            client,
            "Geofence Test Company",
            "geofence-owner@example.com",
        )
        assert registration.status_code == 201

        assert login_company(
            client,
            "geofence-owner@example.com",
        ).status_code == 200

        created = create_geofence(client)
        assert created.status_code == 201

        data = created.json()

        assert data["id"] > 0
        assert data["company_id"] == registration.json()["company"]["id"]
        assert data["name"] == "Main Office"
        assert data["latitude"] == pytest.approx(59.9139)
        assert data["longitude"] == pytest.approx(10.7522)
        assert data["radius_meters"] == 250
        assert data["is_active"] is True
        assert data["created_at"]
        assert data["updated_at"]

        geofence_id = data["id"]

        listed = client.get("/api/company/geofences")

        assert listed.status_code == 200
        assert len(listed.json()) == 1
        assert listed.json()[0]["id"] == geofence_id

        retrieved = client.get(
            f"/api/company/geofences/{geofence_id}"
        )

        assert retrieved.status_code == 200
        assert retrieved.json()["name"] == "Main Office"

        updated = client.patch(
            f"/api/company/geofences/{geofence_id}",
            json={
                "name": "Updated Main Office",
                "radius_meters": 500,
                "is_active": False,
            },
        )

        assert updated.status_code == 200
        assert updated.json()["name"] == "Updated Main Office"
        assert updated.json()["radius_meters"] == 500
        assert updated.json()["is_active"] is False

        verified = client.get(
            f"/api/company/geofences/{geofence_id}"
        )

        assert verified.status_code == 200
        assert verified.json()["name"] == "Updated Main Office"

        deleted = client.delete(
            f"/api/company/geofences/{geofence_id}"
        )

        assert deleted.status_code == 204

        missing = client.get(
            f"/api/company/geofences/{geofence_id}"
        )

        assert missing.status_code == 404

        listed_after_delete = client.get("/api/company/geofences")

        assert listed_after_delete.status_code == 200
        assert listed_after_delete.json() == []

    finally:
        client.close()


def test_companies_cannot_access_each_others_geofences(test_environment):
    client_a, _ = test_environment
    client_b = type(client_a)(client_a.app)

    try:
        registration_a = register_company(
            client_a,
            "Geofence Company Alpha",
            "geofence-alpha@example.com",
        )
        registration_b = register_company(
            client_b,
            "Geofence Company Beta",
            "geofence-beta@example.com",
        )

        assert registration_a.status_code == 201
        assert registration_b.status_code == 201

        assert login_company(
            client_a,
            "geofence-alpha@example.com",
        ).status_code == 200

        assert login_company(
            client_b,
            "geofence-beta@example.com",
        ).status_code == 200

        geofence_a = create_geofence(client_a, "Alpha Office")
        geofence_b = create_geofence(client_b, "Beta Office")

        assert geofence_a.status_code == 201
        assert geofence_b.status_code == 201

        geofence_a_id = geofence_a.json()["id"]
        geofence_b_id = geofence_b.json()["id"]

        list_a = client_a.get("/api/company/geofences")

        assert list_a.status_code == 200
        assert [item["name"] for item in list_a.json()] == [
            "Alpha Office"
        ]

        assert client_a.get(
            f"/api/company/geofences/{geofence_b_id}"
        ).status_code == 404

        assert client_a.patch(
            f"/api/company/geofences/{geofence_b_id}",
            json={"name": "Unauthorized Change"},
        ).status_code == 404

        assert client_a.delete(
            f"/api/company/geofences/{geofence_b_id}"
        ).status_code == 404

        own_b = client_b.get(
            f"/api/company/geofences/{geofence_b_id}"
        )

        assert own_b.status_code == 200
        assert own_b.json()["name"] == "Beta Office"

        assert client_b.get(
            f"/api/company/geofences/{geofence_a_id}"
        ).status_code == 404

    finally:
        client_a.close()
        client_b.close()


def test_company_member_has_read_only_geofence_permissions(
    test_environment
):
    client, SessionLocal = test_environment

    try:
        registration = register_company(
            client,
            "Geofence Member Company",
            "geofence-member@example.com",
        )
        assert registration.status_code == 201

        assert login_company(
            client,
            "geofence-member@example.com",
        ).status_code == 200

        created = create_geofence(client)
        assert created.status_code == 201

        geofence_id = created.json()["id"]

        db = SessionLocal()
        try:
            company_user = db.query(CompanyUser).filter(
                CompanyUser.email == "geofence-member@example.com"
            ).one()

            company_user.role = "member"
            db.commit()
        finally:
            db.close()

        listed = client.get("/api/company/geofences")

        assert listed.status_code == 200
        assert len(listed.json()) == 1

        retrieved = client.get(
            f"/api/company/geofences/{geofence_id}"
        )

        assert retrieved.status_code == 200

        assert create_geofence(
            client,
            "Unauthorized Member Geofence",
        ).status_code == 403

        assert client.patch(
            f"/api/company/geofences/{geofence_id}",
            json={"name": "Unauthorized Update"},
        ).status_code == 403

        assert client.delete(
            f"/api/company/geofences/{geofence_id}"
        ).status_code == 403

        verified = client.get(
            f"/api/company/geofences/{geofence_id}"
        )

        assert verified.status_code == 200
        assert verified.json()["name"] == "Main Office"

    finally:
        client.close()


@pytest.mark.parametrize(
    "payload",
    [
        {
            "name": "",
            "latitude": 59.9,
            "longitude": 10.7,
            "radius_meters": 250,
        },
        {
            "name": "Invalid Latitude",
            "latitude": 91,
            "longitude": 10.7,
            "radius_meters": 250,
        },
        {
            "name": "Invalid Longitude",
            "latitude": 59.9,
            "longitude": 181,
            "radius_meters": 250,
        },
        {
            "name": "Radius Too Small",
            "latitude": 59.9,
            "longitude": 10.7,
            "radius_meters": 9,
        },
        {
            "name": "Radius Too Large",
            "latitude": 59.9,
            "longitude": 10.7,
            "radius_meters": 100001,
        },
    ],
)
def test_geofence_creation_rejects_invalid_data(
    test_environment,
    payload,
):
    client, _ = test_environment

    try:
        registration = register_company(
            client,
            "Geofence Validation Company",
            "geofence-validation@example.com",
        )
        assert registration.status_code == 201

        assert login_company(
            client,
            "geofence-validation@example.com",
        ).status_code == 200

        response = client.post(
            "/api/company/geofences",
            json=payload,
        )

        assert response.status_code == 422

    finally:
        client.close()


def test_geofence_update_rejects_empty_and_null_values(test_environment):
    client, _ = test_environment

    try:
        registration = register_company(
            client,
            "Geofence Update Validation",
            "geofence-update@example.com",
        )
        assert registration.status_code == 201

        assert login_company(
            client,
            "geofence-update@example.com",
        ).status_code == 200

        created = create_geofence(client)
        assert created.status_code == 201

        geofence_id = created.json()["id"]

        empty_update = client.patch(
            f"/api/company/geofences/{geofence_id}",
            json={},
        )

        assert empty_update.status_code == 422

        null_update = client.patch(
            f"/api/company/geofences/{geofence_id}",
            json={"name": None},
        )

        assert null_update.status_code == 422

        verified = client.get(
            f"/api/company/geofences/{geofence_id}"
        )

        assert verified.status_code == 200
        assert verified.json()["name"] == "Main Office"

    finally:
        client.close()


def test_geofence_write_routes_enforce_same_origin(test_environment):
    client, _ = test_environment

    try:
        registration = register_company(
            client,
            "Geofence Origin Company",
            "geofence-origin@example.com",
        )
        assert registration.status_code == 201

        assert login_company(
            client,
            "geofence-origin@example.com",
        ).status_code == 200

        rejected_creation = client.post(
            "/api/company/geofences",
            headers={"Origin": "https://attacker.example"},
            json={
                "name": "Rejected Geofence",
                "latitude": 59.9,
                "longitude": 10.7,
                "radius_meters": 250,
            },
        )

        assert rejected_creation.status_code == 403

        accepted_creation = create_geofence(client)
        assert accepted_creation.status_code == 201

        geofence_id = accepted_creation.json()["id"]

        rejected_update = client.patch(
            f"/api/company/geofences/{geofence_id}",
            headers={"Origin": "https://attacker.example"},
            json={"name": "Rejected Update"},
        )

        assert rejected_update.status_code == 403

        rejected_delete = client.delete(
            f"/api/company/geofences/{geofence_id}",
            headers={"Origin": "https://attacker.example"},
        )

        assert rejected_delete.status_code == 403

        verified = client.get(
            f"/api/company/geofences/{geofence_id}"
        )

        assert verified.status_code == 200
        assert verified.json()["name"] == "Main Office"

    finally:
        client.close()


# ---------------------------------------------------------------------------
# Geofence GPS transition tests
# ---------------------------------------------------------------------------

def create_tracking_agent(client, agent_code):
    response = client.post(
        "/api/company/agents",
        json={
            "agent_code": agent_code,
            "name": f"Tracking Agent {agent_code}",
        },
    )

    assert response.status_code == 201, response.text
    return response.json()


def upload_gps(
    client,
    agent_code,
    device_token,
    request_id,
    latitude,
    longitude,
    recorded_at,
    accuracy=None,
):
    payload = {
        "client_request_id": request_id,
        "latitude": latitude,
        "longitude": longitude,
        "recorded_at": recorded_at,
    }

    if accuracy is not None:
        payload["accuracy"] = accuracy

    return client.post(
        f"/api/agents/{agent_code}/locations",
        headers={
            "Authorization": f"Bearer {device_token}",
        },
        json=payload,
    )


def create_geofence_at(
    client,
    name,
    latitude=59.9139,
    longitude=10.7522,
    radius_meters=250,
    is_active=True,
):
    return client.post(
        "/api/company/geofences",
        json={
            "name": name,
            "latitude": latitude,
            "longitude": longitude,
            "radius_meters": radius_meters,
            "is_active": is_active,
        },
    )


def test_gps_readings_generate_enter_and_exit_events(test_environment):
    client, _ = test_environment

    try:
        registration = register_company(
            client,
            "Geofence Transition Company",
            "transition@example.com",
        )
        assert registration.status_code == 201

        assert login_company(
            client,
            "transition@example.com",
        ).status_code == 200

        geofence = create_geofence_at(client, "Transition Office")
        assert geofence.status_code == 201

        agent = create_tracking_agent(client, "TRANSITION-001")
        token = agent["device_token"]

        # First reading establishes the initial outside position.
        first = upload_gps(
            client,
            "TRANSITION-001",
            token,
            "10000000-0000-4000-8000-000000000001",
            59.9139,
            10.7622,
            "2026-12-01T10:00:00Z",
        )
        assert first.status_code == 201, first.text

        # Outside -> inside must create ENTER.
        second = upload_gps(
            client,
            "TRANSITION-001",
            token,
            "10000000-0000-4000-8000-000000000002",
            59.9139,
            10.7522,
            "2026-12-01T10:01:00Z",
        )
        assert second.status_code == 201, second.text

        # Staying inside must not create another event.
        third = upload_gps(
            client,
            "TRANSITION-001",
            token,
            "10000000-0000-4000-8000-000000000003",
            59.9140,
            10.7522,
            "2026-12-01T10:02:00Z",
        )
        assert third.status_code == 201, third.text

        # Inside -> outside must create EXIT.
        fourth = upload_gps(
            client,
            "TRANSITION-001",
            token,
            "10000000-0000-4000-8000-000000000004",
            59.9139,
            10.7622,
            "2026-12-01T10:03:00Z",
        )
        assert fourth.status_code == 201, fourth.text

        events = client.get("/api/company/geofences/events")

        assert events.status_code == 200
        assert [event["event_type"] for event in events.json()] == [
            "EXIT",
            "ENTER",
        ]

        assert all(
            event["geofence_id"] == geofence.json()["id"]
            for event in events.json()
        )

    finally:
        client.close()


def test_duplicate_gps_request_does_not_duplicate_geofence_event(
    test_environment
):
    client, _ = test_environment

    try:
        registration = register_company(
            client,
            "Geofence Duplicate Company",
            "duplicate-geofence@example.com",
        )
        assert registration.status_code == 201

        assert login_company(
            client,
            "duplicate-geofence@example.com",
        ).status_code == 200

        create_geofence_at(client, "Duplicate Test Office")

        agent = create_tracking_agent(client, "DUPLICATE-001")
        token = agent["device_token"]

        first = upload_gps(
            client,
            "DUPLICATE-001",
            token,
            "20000000-0000-4000-8000-000000000001",
            59.9139,
            10.7622,
            "2026-12-01T11:00:00Z",
        )
        assert first.status_code == 201

        request_id = "20000000-0000-4000-8000-000000000002"

        second = upload_gps(
            client,
            "DUPLICATE-001",
            token,
            request_id,
            59.9139,
            10.7522,
            "2026-12-01T11:01:00Z",
        )
        assert second.status_code == 201, second.text

        duplicate = upload_gps(
            client,
            "DUPLICATE-001",
            token,
            request_id,
            59.9139,
            10.7522,
            "2026-12-01T11:01:00Z",
        )
        assert duplicate.status_code == 200, duplicate.text
        assert duplicate.json()["id"] == second.json()["id"]

        events = client.get("/api/company/geofences/events")

        assert events.status_code == 200
        assert len(events.json()) == 1
        assert events.json()[0]["event_type"] == "ENTER"

    finally:
        client.close()


def test_inaccurate_and_out_of_order_gps_readings_do_not_create_transitions(
    test_environment
):
    client, _ = test_environment

    try:
        registration = register_company(
            client,
            "Geofence Accuracy Company",
            "accuracy-geofence@example.com",
        )
        assert registration.status_code == 201

        assert login_company(
            client,
            "accuracy-geofence@example.com",
        ).status_code == 200

        create_geofence_at(client, "Accuracy Test Office")

        agent = create_tracking_agent(client, "ACCURACY-001")
        token = agent["device_token"]

        # Establish an accurate outside position.
        first = upload_gps(
            client,
            "ACCURACY-001",
            token,
            "30000000-0000-4000-8000-000000000001",
            59.9139,
            10.7622,
            "2026-12-01T12:00:00Z",
            accuracy=10,
        )
        assert first.status_code == 201

        # An inaccurate inside reading must not trigger ENTER.
        inaccurate = upload_gps(
            client,
            "ACCURACY-001",
            token,
            "30000000-0000-4000-8000-000000000002",
            59.9139,
            10.7522,
            "2026-12-01T12:01:00Z",
            accuracy=150,
        )
        assert inaccurate.status_code == 201

        # A later accurate inside reading compares with the last
        # accurate outside position and must trigger ENTER.
        accurate_inside = upload_gps(
            client,
            "ACCURACY-001",
            token,
            "30000000-0000-4000-8000-000000000003",
            59.9139,
            10.7522,
            "2026-12-01T12:02:00Z",
            accuracy=10,
        )
        assert accurate_inside.status_code == 201

        # An older outside reading must not reverse the current state.
        stale = upload_gps(
            client,
            "ACCURACY-001",
            token,
            "30000000-0000-4000-8000-000000000004",
            59.9139,
            10.7622,
            "2026-12-01T12:01:30Z",
            accuracy=10,
        )
        assert stale.status_code == 201

        events = client.get("/api/company/geofences/events")

        assert events.status_code == 200
        assert len(events.json()) == 1
        assert events.json()[0]["event_type"] == "ENTER"

    finally:
        client.close()


def test_overlapping_and_inactive_geofences_generate_independent_events(
    test_environment
):
    client, _ = test_environment

    try:
        registration = register_company(
            client,
            "Geofence Overlap Company",
            "overlap@example.com",
        )
        assert registration.status_code == 201

        assert login_company(
            client,
            "overlap@example.com",
        ).status_code == 200

        active_a = create_geofence_at(
            client,
            "Active Office A",
        )
        active_b = create_geofence_at(
            client,
            "Active Office B",
        )
        inactive = create_geofence_at(
            client,
            "Inactive Office",
            is_active=False,
        )

        assert active_a.status_code == 201
        assert active_b.status_code == 201
        assert inactive.status_code == 201

        agent = create_tracking_agent(client, "OVERLAP-001")
        token = agent["device_token"]

        first = upload_gps(
            client,
            "OVERLAP-001",
            token,
            "40000000-0000-4000-8000-000000000001",
            59.9139,
            10.7622,
            "2026-12-01T13:00:00Z",
        )
        assert first.status_code == 201

        second = upload_gps(
            client,
            "OVERLAP-001",
            token,
            "40000000-0000-4000-8000-000000000002",
            59.9139,
            10.7522,
            "2026-12-01T13:01:00Z",
        )
        assert second.status_code == 201

        events = client.get("/api/company/geofences/events")

        assert events.status_code == 200
        assert len(events.json()) == 2
        assert all(
            event["event_type"] == "ENTER"
            for event in events.json()
        )

        event_geofence_ids = {
            event["geofence_id"]
            for event in events.json()
        }

        assert event_geofence_ids == {
            active_a.json()["id"],
            active_b.json()["id"],
        }
        assert inactive.json()["id"] not in event_geofence_ids

    finally:
        client.close()


def test_geofence_event_history_is_company_isolated_and_filterable(
    test_environment
):
    client_a, _ = test_environment
    client_b = type(client_a)(client_a.app)

    try:
        registration_a = register_company(
            client_a,
            "Event History Alpha",
            "event-alpha@example.com",
        )
        registration_b = register_company(
            client_b,
            "Event History Beta",
            "event-beta@example.com",
        )

        assert registration_a.status_code == 201
        assert registration_b.status_code == 201

        assert login_company(
            client_a,
            "event-alpha@example.com",
        ).status_code == 200

        assert login_company(
            client_b,
            "event-beta@example.com",
        ).status_code == 200

        fence_a = create_geofence_at(client_a, "Alpha Office")
        fence_b = create_geofence_at(client_b, "Beta Office")

        assert fence_a.status_code == 201
        assert fence_b.status_code == 201

        agent_a = create_tracking_agent(client_a, "EVENT-ALPHA-001")
        agent_b = create_tracking_agent(client_b, "EVENT-BETA-001")

        # Generate one ENTER event for Company A.
        assert upload_gps(
            client_a,
            "EVENT-ALPHA-001",
            agent_a["device_token"],
            "50000000-0000-4000-8000-000000000001",
            59.9139,
            10.7622,
            "2026-12-01T14:00:00Z",
        ).status_code == 201

        assert upload_gps(
            client_a,
            "EVENT-ALPHA-001",
            agent_a["device_token"],
            "50000000-0000-4000-8000-000000000002",
            59.9139,
            10.7522,
            "2026-12-01T14:01:00Z",
        ).status_code == 201

        # Generate one ENTER event for Company B.
        assert upload_gps(
            client_b,
            "EVENT-BETA-001",
            agent_b["device_token"],
            "60000000-0000-4000-8000-000000000001",
            59.9139,
            10.7622,
            "2026-12-01T14:00:00Z",
        ).status_code == 201

        assert upload_gps(
            client_b,
            "EVENT-BETA-001",
            agent_b["device_token"],
            "60000000-0000-4000-8000-000000000002",
            59.9139,
            10.7522,
            "2026-12-01T14:01:00Z",
        ).status_code == 201

        history_a = client_a.get("/api/company/geofences/events")
        history_b = client_b.get("/api/company/geofences/events")

        assert history_a.status_code == 200
        assert history_b.status_code == 200

        assert len(history_a.json()) == 1
        assert len(history_b.json()) == 1

        assert history_a.json()[0]["geofence_id"] == fence_a.json()["id"]
        assert history_b.json()[0]["geofence_id"] == fence_b.json()["id"]

        # A company cannot obtain another company's events by ID filter.
        foreign_filter = client_a.get(
            "/api/company/geofences/events",
            params={"geofence_id": fence_b.json()["id"]},
        )

        assert foreign_filter.status_code == 200
        assert foreign_filter.json() == []

        own_filter = client_a.get(
            "/api/company/geofences/events",
            params={"geofence_id": fence_a.json()["id"]},
        )

        assert own_filter.status_code == 200
        assert len(own_filter.json()) == 1

        invalid_limit = client_a.get(
            "/api/company/geofences/events",
            params={"limit": 0},
        )
        assert invalid_limit.status_code == 422

    finally:
        client_a.close()
        client_b.close()