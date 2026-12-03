from app.models import AdminSession, Agent, Location
from app.routers.auth import COOKIE_NAME, hash_session_token

from tests.conftest import TEST_PASSWORD


def login(client, password=TEST_PASSWORD):
    return client.post(
        "/api/auth/login",
        json={"password": password}
    )


def register_agent(client, agent_code="TEST-001"):
    return client.post(
        "/api/agents",
        json={
            "agent_code": agent_code,
            "name": "Test GPS Agent"
        }
    )


def test_health_endpoint(test_environment):
    client, _ = test_environment

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["application"] == "GPS Agent Tracker"


def test_agent_list_requires_admin_login(test_environment):
    client, _ = test_environment

    response = client.get("/api/agents")

    assert response.status_code == 401


def test_invalid_admin_password_is_rejected(test_environment):
    client, _ = test_environment

    response = login(client, "Definitely-Wrong-Password")

    assert response.status_code == 401
    assert "Invalid administrator password" in response.json()["detail"]


def test_admin_login_creates_valid_session(test_environment):
    client, SessionLocal = test_environment

    response = login(client)

    assert response.status_code == 200
    assert response.json()["authenticated"] is True
    assert COOKIE_NAME in response.cookies

    cookie = response.cookies.get(COOKIE_NAME)
    assert cookie

    # The database must contain only the hash, not the raw cookie.
    db = SessionLocal()
    try:
        stored_sessions = db.query(AdminSession).all()

        assert len(stored_sessions) == 1
        assert stored_sessions[0].token_hash == hash_session_token(cookie)
        assert stored_sessions[0].token_hash != cookie
    finally:
        db.close()

    current = client.get("/api/auth/me")

    assert current.status_code == 200
    assert current.json()["authenticated"] is True


def test_device_can_report_location_without_admin_login(test_environment):
    admin_client, SessionLocal = test_environment

    login_response = login(admin_client)
    assert login_response.status_code == 200

    registration = register_agent(admin_client)

    assert registration.status_code == 201

    registered_agent = registration.json()
    device_token = registered_agent["device_token"]
    agent_code = registered_agent["agent_code"]

    # Verify that the database stores a hash, not the device token.
    db = SessionLocal()
    try:
        agent = db.query(Agent).filter(
            Agent.agent_code == agent_code
        ).first()

        assert agent is not None
        assert agent.device_token_hash == __import__("hashlib").sha256(
            device_token.encode("utf-8")
        ).hexdigest()
        assert agent.device_token_hash != device_token
    finally:
        db.close()

    # A completely separate client has no administrator cookie.
    device_client = type(admin_client)(admin_client.app)

    try:
        response = device_client.post(
            f"/api/agents/{agent_code}/locations",
            headers={"Authorization": f"Bearer {device_token}"},
            json={
                "latitude": 60.1234,
                "longitude": 11.5678,
                "accuracy": 8.0,
                "speed": 0.0,
                "heading": 90.0
            }
        )

        assert response.status_code == 201
        assert response.json()["agent_id"] == registered_agent["id"]
    finally:
        device_client.close()

    # GPS reporting must not require an administrator cookie.
    assert COOKIE_NAME not in device_client.cookies


def test_invalid_device_token_is_rejected(test_environment):
    admin_client, _ = test_environment

    login_response = login(admin_client)
    assert login_response.status_code == 200

    registration = register_agent(admin_client)
    assert registration.status_code == 201

    agent_code = registration.json()["agent_code"]

    device_client = type(admin_client)(admin_client.app)

    try:
        response = device_client.post(
            f"/api/agents/{agent_code}/locations",
            headers={"Authorization": "Bearer incorrect-device-token"},
            json={
                "latitude": 60.0,
                "longitude": 11.0
            }
        )

        assert response.status_code == 401
    finally:
        device_client.close()


def test_duplicate_location_request_returns_existing_record(test_environment):
    admin_client, SessionLocal = test_environment

    assert login(admin_client).status_code == 200

    registration = register_agent(admin_client)
    assert registration.status_code == 201

    agent = registration.json()
    agent_code = agent["agent_code"]
    device_token = agent["device_token"]

    device_client = type(admin_client)(admin_client.app)

    payload = {
        "client_request_id": "a1a1a1a1-1111-4111-8111-111111111111",
        "latitude": 60.0,
        "longitude": 11.0,
        "accuracy": 5.0
    }

    headers = {"Authorization": f"Bearer {device_token}"}

    try:
        first = device_client.post(
            f"/api/agents/{agent_code}/locations",
            headers=headers,
            json=payload
        )

        second = device_client.post(
            f"/api/agents/{agent_code}/locations",
            headers=headers,
            json=payload
        )

        assert first.status_code == 201
        assert second.status_code == 200
        assert first.json()["id"] == second.json()["id"]

        db = SessionLocal()
        try:
            assert db.query(Location).count() == 1
        finally:
            db.close()
    finally:
        device_client.close()


def test_same_request_uuid_is_allowed_for_different_agents(test_environment):
    admin_client, SessionLocal = test_environment

    assert login(admin_client).status_code == 200

    first_registration = register_agent(admin_client, "TEST-001")
    second_registration = register_agent(admin_client, "TEST-002")

    assert first_registration.status_code == 201
    assert second_registration.status_code == 201

    request_id = "b2b2b2b2-2222-4222-8222-222222222222"

    device_client = type(admin_client)(admin_client.app)

    try:
        first = device_client.post(
            f"/api/agents/{first_registration.json()['agent_code']}/locations",
            headers={
                "Authorization": (
                    f"Bearer {first_registration.json()['device_token']}"
                )
            },
            json={
                "client_request_id": request_id,
                "latitude": 60.0,
                "longitude": 11.0
            }
        )

        second = device_client.post(
            f"/api/agents/{second_registration.json()['agent_code']}/locations",
            headers={
                "Authorization": (
                    f"Bearer {second_registration.json()['device_token']}"
                )
            },
            json={
                "client_request_id": request_id,
                "latitude": 61.0,
                "longitude": 12.0
            }
        )

        assert first.status_code == 201
        assert second.status_code == 201
        assert first.json()["id"] != second.json()["id"]

        db = SessionLocal()
        try:
            assert db.query(Location).count() == 2
        finally:
            db.close()
    finally:
        device_client.close()


def test_invalid_location_request_uuid_is_rejected(test_environment):
    admin_client, _ = test_environment

    assert login(admin_client).status_code == 200

    registration = register_agent(admin_client)
    assert registration.status_code == 201

    agent = registration.json()
    device_client = type(admin_client)(admin_client.app)

    try:
        response = device_client.post(
            f"/api/agents/{agent['agent_code']}/locations",
            headers={
                "Authorization": f"Bearer {agent['device_token']}"
            },
            json={
                "client_request_id": "not-a-valid-uuid",
                "latitude": 60.0,
                "longitude": 11.0
            }
        )

        assert response.status_code == 422
    finally:
        device_client.close()


def create_test_location_history(client, agent_code="TEST-001"):
    assert login(client).status_code == 200

    registration = register_agent(client, agent_code)
    assert registration.status_code == 201

    agent = registration.json()
    device_client = type(client)(client.app)

    timestamps = [
        "2026-01-01T10:00:00Z",
        "2026-01-01T10:30:00Z",
        "2026-01-01T11:00:00Z"
    ]

    try:
        for index, timestamp in enumerate(timestamps):
            response = device_client.post(
                f"/api/agents/{agent_code}/locations",
                headers={
                    "Authorization": f"Bearer {agent['device_token']}"
                },
                json={
                    "latitude": 60.0 + index,
                    "longitude": 11.0 + index,
                    "recorded_at": timestamp
                }
            )

            assert response.status_code == 201
    finally:
        device_client.close()

    return agent_code


def test_location_history_start_date_filter(test_environment):
    client, _ = test_environment
    agent_code = create_test_location_history(client)

    response = client.get(
        f"/api/agents/{agent_code}/locations",
        params={"start": "2026-01-01T10:30:00Z"}
    )

    assert response.status_code == 200
    assert [item["latitude"] for item in response.json()] == [62.0, 61.0]


def test_location_history_end_date_filter(test_environment):
    client, _ = test_environment
    agent_code = create_test_location_history(client)

    response = client.get(
        f"/api/agents/{agent_code}/locations",
        params={"end": "2026-01-01T10:30:00Z"}
    )

    assert response.status_code == 200
    assert [item["latitude"] for item in response.json()] == [61.0, 60.0]


def test_location_history_start_and_end_date_filters(test_environment):
    client, _ = test_environment
    agent_code = create_test_location_history(client)

    response = client.get(
        f"/api/agents/{agent_code}/locations",
        params={
            "start": "2026-01-01T10:15:00Z",
            "end": "2026-01-01T10:45:00Z"
        }
    )

    assert response.status_code == 200
    assert [item["latitude"] for item in response.json()] == [61.0]


def test_location_history_rejects_reversed_date_range(test_environment):
    client, _ = test_environment
    agent_code = create_test_location_history(client)

    response = client.get(
        f"/api/agents/{agent_code}/locations",
        params={
            "start": "2026-01-01T11:00:00Z",
            "end": "2026-01-01T10:00:00Z"
        }
    )

    assert response.status_code == 422

def test_admin_login_rejects_foreign_origin(test_environment):
    client, SessionLocal = test_environment

    response = client.post(
        "/api/auth/login",
        headers={"Origin": "https://attacker.example"},
        json={"password": TEST_PASSWORD}
    )

    assert response.status_code == 403
    assert COOKIE_NAME not in client.cookies

    db = SessionLocal()
    try:
        assert db.query(AdminSession).count() == 0
    finally:
        db.close()


def test_admin_login_rejects_cross_site_fetch(test_environment):
    client, SessionLocal = test_environment

    response = client.post(
        "/api/auth/login",
        headers={
            "Origin": "http://testserver",
            "Sec-Fetch-Site": "cross-site"
        },
        json={"password": TEST_PASSWORD}
    )

    assert response.status_code == 403

    db = SessionLocal()
    try:
        assert db.query(AdminSession).count() == 0
    finally:
        db.close()


def test_admin_logout_rejects_cross_origin_requests(test_environment):
    client, _ = test_environment

    login_response = login(client)
    assert login_response.status_code == 200
    assert client.get("/api/auth/me").status_code == 200

    foreign_origin = client.post(
        "/api/auth/logout",
        headers={"Origin": "https://attacker.example"}
    )
    assert foreign_origin.status_code == 403
    assert client.get("/api/auth/me").status_code == 200

    cross_site = client.post(
        "/api/auth/logout",
        headers={
            "Origin": "http://testserver",
            "Sec-Fetch-Site": "cross-site"
        }
    )
    assert cross_site.status_code == 403
    assert client.get("/api/auth/me").status_code == 200

    accepted = client.post(
        "/api/auth/logout",
        headers={"Origin": "http://testserver"}
    )
    assert accepted.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_admin_logout_invalidates_session(test_environment):
    client, _ = test_environment

    response = login(client)
    assert response.status_code == 200

    assert client.get("/api/auth/me").status_code == 200

    logout_response = client.post("/api/auth/logout")

    assert logout_response.status_code == 200
    assert logout_response.json()["authenticated"] is False

    current = client.get("/api/auth/me")

    assert current.status_code == 401


def test_location_history_requires_admin_login(test_environment):
    client, _ = test_environment

    response = client.get("/api/agents/TEST-001/locations")

    assert response.status_code == 401


def test_agent_registration_requires_admin_login(test_environment):
    client, _ = test_environment

    response = register_agent(client)

    assert response.status_code == 401


def test_agent_registration_rejects_duplicate_code(test_environment):
    client, _ = test_environment

    assert login(client).status_code == 200

    first = register_agent(client)
    second = register_agent(client)

    assert first.status_code == 201
    assert second.status_code == 409


def test_agent_list_does_not_expose_device_token(test_environment):
    client, _ = test_environment

    assert login(client).status_code == 200

    registration = register_agent(client)
    assert registration.status_code == 201

    device_token = registration.json()["device_token"]

    response = client.get("/api/agents")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert "device_token" not in response.json()[0]
    assert device_token not in response.text


def test_invalid_location_coordinates_are_rejected(test_environment):
    admin_client, _ = test_environment

    assert login(admin_client).status_code == 200

    registration = register_agent(admin_client)
    assert registration.status_code == 201

    agent_code = registration.json()["agent_code"]
    device_token = registration.json()["device_token"]

    response = admin_client.post(
        f"/api/agents/{agent_code}/locations",
        headers={"Authorization": f"Bearer {device_token}"},
        json={
            "latitude": 120.0,
            "longitude": 11.0
        }
    )

    assert response.status_code == 422

def test_location_accepts_small_future_clock_difference(test_environment):
    from datetime import datetime, timedelta, timezone

    client, _ = test_environment

    assert login(client).status_code == 200

    registration = register_agent(client)
    assert registration.status_code == 201

    agent = registration.json()
    timestamp = (
        datetime.now(timezone.utc) + timedelta(minutes=2)
    ).isoformat()

    response = client.post(
        f"/api/agents/{agent['agent_code']}/locations",
        headers={
            "Authorization": f"Bearer {agent['device_token']}"
        },
        json={
            "latitude": 60.0,
            "longitude": 11.0,
            "recorded_at": timestamp
        }
    )

    assert response.status_code == 201


def test_location_rejects_timestamp_too_far_in_future(test_environment):
    from datetime import datetime, timedelta, timezone

    client, _ = test_environment

    assert login(client).status_code == 200

    registration = register_agent(client)
    assert registration.status_code == 201

    agent = registration.json()
    timestamp = (
        datetime.now(timezone.utc) + timedelta(minutes=6)
    ).isoformat()

    response = client.post(
        f"/api/agents/{agent['agent_code']}/locations",
        headers={
            "Authorization": f"Bearer {agent['device_token']}"
        },
        json={
            "latitude": 60.0,
            "longitude": 11.0,
            "recorded_at": timestamp
        }
    )

    assert response.status_code == 422


def test_location_accepts_old_timestamp(test_environment):
    from datetime import datetime, timedelta, timezone

    client, _ = test_environment

    assert login(client).status_code == 200

    registration = register_agent(client)
    assert registration.status_code == 201

    agent = registration.json()
    timestamp = (
        datetime.now(timezone.utc) - timedelta(days=30)
    ).isoformat()

    response = client.post(
        f"/api/agents/{agent['agent_code']}/locations",
        headers={
            "Authorization": f"Bearer {agent['device_token']}"
        },
        json={
            "latitude": 60.0,
            "longitude": 11.0,
            "recorded_at": timestamp
        }
    )

    assert response.status_code == 201

def test_admin_can_send_message_to_agent(test_environment):
    client, _ = test_environment

    assert login(client).status_code == 200
    registration = register_agent(client, "MSG-001")
    assert registration.status_code == 201

    response = client.post(
        "/api/agents/MSG-001/messages",
        json={"body": "Please check in."}
    )

    assert response.status_code == 201

    message = response.json()
    assert message["body"] == "Please check in."
    assert message["status"] == "pending"
    assert message["delivered_at"] is None


def test_message_admin_routes_require_login(test_environment):
    client, _ = test_environment

    send_response = client.post(
        "/api/agents/MSG-001/messages",
        json={"body": "Test message"}
    )

    history_response = client.get(
        "/api/agents/MSG-001/messages"
    )

    assert send_response.status_code == 401
    assert history_response.status_code == 401


def test_message_body_validation(test_environment):
    client, _ = test_environment

    assert login(client).status_code == 200
    registration = register_agent(client, "MSG-002")
    assert registration.status_code == 201

    empty_response = client.post(
        "/api/agents/MSG-002/messages",
        json={"body": "   "}
    )

    long_response = client.post(
        "/api/agents/MSG-002/messages",
        json={"body": "x" * 281}
    )

    valid_response = client.post(
        "/api/agents/MSG-002/messages",
        json={"body": "x" * 280}
    )

    assert empty_response.status_code == 422
    assert long_response.status_code == 422
    assert valid_response.status_code == 201
    assert len(valid_response.json()["body"]) == 280


def test_device_receives_own_messages_and_marks_them_delivered(test_environment):
    client, _ = test_environment

    assert login(client).status_code == 200

    registration = register_agent(client, "MSG-003")
    assert registration.status_code == 201

    agent = registration.json()
    agent_code = agent["agent_code"]
    device_token = agent["device_token"]

    sent = client.post(
        f"/api/agents/{agent_code}/messages",
        json={"body": "Return to base."}
    )

    assert sent.status_code == 201
    assert sent.json()["status"] == "pending"

    response = client.get(
        f"/api/agents/{agent_code}/messages/pending",
        headers={"Authorization": f"Bearer {device_token}"}
    )

    assert response.status_code == 200
    messages = response.json()

    assert len(messages) == 1
    assert messages[0]["body"] == "Return to base."
    assert messages[0]["status"] == "delivered"
    assert messages[0]["delivered_at"] is not None

    # A delivered message must not be returned again.
    second_response = client.get(
        f"/api/agents/{agent_code}/messages/pending",
        headers={"Authorization": f"Bearer {device_token}"}
    )

    assert second_response.status_code == 200
    assert second_response.json() == []


def test_device_cannot_access_another_agents_messages(test_environment):
    client, _ = test_environment

    assert login(client).status_code == 200

    first_registration = register_agent(client, "MSG-004")
    second_registration = register_agent(client, "MSG-005")

    assert first_registration.status_code == 201
    assert second_registration.status_code == 201

    first_agent = first_registration.json()
    second_agent = second_registration.json()

    sent = client.post(
        f"/api/agents/{second_agent['agent_code']}/messages",
        json={"body": "Private message for second device."}
    )

    assert sent.status_code == 201

    # The first device's token must not authorize access to the second device.
    response = client.get(
        f"/api/agents/{second_agent['agent_code']}/messages/pending",
        headers={
            "Authorization": f"Bearer {first_agent['device_token']}"
        }
    )

    assert response.status_code == 401

    # The second device can retrieve its own message.
    own_response = client.get(
        f"/api/agents/{second_agent['agent_code']}/messages/pending",
        headers={
            "Authorization": f"Bearer {second_agent['device_token']}"
        }
    )

    assert own_response.status_code == 200
    assert len(own_response.json()) == 1
    assert own_response.json()[0]["body"] == "Private message for second device."


def test_pending_messages_reject_missing_or_invalid_device_token(test_environment):
    client, _ = test_environment

    assert login(client).status_code == 200
    registration = register_agent(client, "MSG-006")
    assert registration.status_code == 201

    agent_code = registration.json()["agent_code"]

    missing_token = client.get(
        f"/api/agents/{agent_code}/messages/pending"
    )

    invalid_token = client.get(
        f"/api/agents/{agent_code}/messages/pending",
        headers={"Authorization": "Bearer invalid-device-token"}
    )

    assert missing_token.status_code == 401
    assert invalid_token.status_code == 401


def test_admin_can_view_message_history(test_environment):
    client, _ = test_environment

    assert login(client).status_code == 200
    registration = register_agent(client, "MSG-007")
    assert registration.status_code == 201

    first = client.post(
        "/api/agents/MSG-007/messages",
        json={"body": "First message"}
    )
    second = client.post(
        "/api/agents/MSG-007/messages",
        json={"body": "Second message"}
    )

    assert first.status_code == 201
    assert second.status_code == 201

    history = client.get("/api/agents/MSG-007/messages")

    assert history.status_code == 200
    assert len(history.json()) == 2
    assert {item["body"] for item in history.json()} == {
        "First message",
        "Second message"
    }
