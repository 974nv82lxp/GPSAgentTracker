import hashlib

from app.models import Agent, CompanyUser, Location, Message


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


def create_company_agent(client, agent_code):
    return client.post(
        "/api/company/agents",
        json={
            "agent_code": agent_code,
            "name": f"Test Agent {agent_code}",
        },
    )


def test_company_agent_routes_require_company_login(test_environment):
    client, _ = test_environment

    response = client.get("/api/company/agents")

    assert response.status_code == 401


def test_company_agent_registration_assigns_authenticated_company(
    test_environment
):
    client, SessionLocal = test_environment

    registration = register_company(
        client,
        "Company Alpha",
        "alpha@example.com"
    )
    assert registration.status_code == 201

    login = login_company(client, "alpha@example.com")
    assert login.status_code == 200

    response = create_company_agent(client, "ALPHA-001")

    assert response.status_code == 201

    data = response.json()

    assert data["agent_code"] == "ALPHA-001"
    assert data["name"] == "Test Agent ALPHA-001"
    assert data["device_token"]
    assert "device_token_hash" not in data

    db = SessionLocal()
    try:
        company_user = db.query(CompanyUser).filter(
            CompanyUser.email == "alpha@example.com"
        ).one()

        agent = db.query(Agent).filter(
            Agent.agent_code == "ALPHA-001"
        ).one()

        expected_hash = hashlib.sha256(
            data["device_token"].encode("utf-8")
        ).hexdigest()

        assert agent.company_id == company_user.company_id
        assert agent.device_token_hash == expected_hash
        assert agent.device_token_hash != data["device_token"]

        listed = client.get("/api/company/agents")

        assert listed.status_code == 200
        assert len(listed.json()) == 1
        assert listed.json()[0]["agent_code"] == "ALPHA-001"
        assert "device_token" not in listed.text
    finally:
        db.close()


def test_companies_cannot_access_each_others_agents_locations_or_messages(
    test_environment
):
    client_a, _ = test_environment
    client_b = type(client_a)(client_a.app)

    try:
        registration_a = register_company(
            client_a,
            "Company Alpha",
            "alpha@example.com"
        )
        registration_b = register_company(
            client_b,
            "Company Beta",
            "beta@example.com"
        )

        assert registration_a.status_code == 201
        assert registration_b.status_code == 201

        assert login_company(
            client_a,
            "alpha@example.com"
        ).status_code == 200

        assert login_company(
            client_b,
            "beta@example.com"
        ).status_code == 200

        agent_a = create_company_agent(client_a, "ALPHA-001")
        agent_b = create_company_agent(client_b, "BETA-001")

        assert agent_a.status_code == 201
        assert agent_b.status_code == 201

        # Company B creates a GPS location using its device token.
        device_upload = client_b.post(
            "/api/agents/BETA-001/locations",
            headers={
                "Authorization": f"Bearer {agent_b.json()['device_token']}"
            },
            json={
                "client_request_id": "b2b2b2b2-2222-4222-8222-222222222222",
                "latitude": 60.1234,
                "longitude": 11.5678,
            },
        )

        assert device_upload.status_code == 201

        # Company B creates a private message for its agent.
        message_b = client_b.post(
            "/api/company/agents/BETA-001/messages",
            json={"body": "Private message for Company Beta."},
        )

        assert message_b.status_code == 201

        # Company A sees only its own agent.
        list_a = client_a.get("/api/company/agents")

        assert list_a.status_code == 200
        assert [item["agent_code"] for item in list_a.json()] == [
            "ALPHA-001"
        ]

        # Company A cannot retrieve Company B's agent.
        assert client_a.get(
            "/api/company/agents/BETA-001"
        ).status_code == 404

        # Company A cannot retrieve Company B's GPS history.
        assert client_a.get(
            "/api/company/agents/BETA-001/locations"
        ).status_code == 404

        # Company A cannot retrieve Company B's messages.
        assert client_a.get(
            "/api/company/agents/BETA-001/messages"
        ).status_code == 404

        # Company B can still retrieve its own data.
        own_locations = client_b.get(
            "/api/company/agents/BETA-001/locations"
        )
        own_messages = client_b.get(
            "/api/company/agents/BETA-001/messages"
        )

        assert own_locations.status_code == 200
        assert len(own_locations.json()) == 1
        assert own_messages.status_code == 200
        assert len(own_messages.json()) == 1
        assert own_messages.json()[0]["body"] == (
            "Private message for Company Beta."
        )
    finally:
        client_b.close()


def test_company_agent_device_token_still_supports_gps_and_messages(
    test_environment
):
    company_client, SessionLocal = test_environment
    device_client = type(company_client)(company_client.app)

    try:
        registration = register_company(
            company_client,
            "Device Test Company",
            "device@example.com"
        )
        assert registration.status_code == 201

        login = login_company(
            company_client,
            "device@example.com"
        )
        assert login.status_code == 200

        agent_response = create_company_agent(
            company_client,
            "DEVICE-001"
        )
        assert agent_response.status_code == 201

        agent = agent_response.json()
        device_token = agent["device_token"]

        # A separate device client has no company login cookie.
        assert "gps_company_session" not in device_client.cookies

        upload = device_client.post(
            "/api/agents/DEVICE-001/locations",
            headers={"Authorization": f"Bearer {device_token}"},
            json={
                "client_request_id": "c3c3c3c3-3333-4333-8333-333333333333",
                "latitude": 60.0,
                "longitude": 11.0,
            },
        )

        assert upload.status_code == 201

        message = company_client.post(
            "/api/company/agents/DEVICE-001/messages",
            json={"body": "Please report your next location."},
        )

        assert message.status_code == 201
        assert message.json()["status"] == "pending"

        pending = device_client.get(
            "/api/agents/DEVICE-001/messages/pending",
            headers={"Authorization": f"Bearer {device_token}"},
        )

        assert pending.status_code == 200
        assert len(pending.json()) == 1
        assert pending.json()[0]["body"] == (
            "Please report your next location."
        )
        assert pending.json()[0]["status"] == "delivered"

        db = SessionLocal()
        try:
            stored_agent = db.query(Agent).filter(
                Agent.agent_code == "DEVICE-001"
            ).one()

            assert db.query(Location).filter(
                Location.agent_id == stored_agent.id
            ).count() == 1

            assert db.query(Message).filter(
                Message.agent_id == stored_agent.id,
                Message.status == "delivered"
            ).count() == 1
        finally:
            db.close()
    finally:
        device_client.close()


def test_company_member_has_read_only_agent_permissions(test_environment):
    client, SessionLocal = test_environment

    registration = register_company(
        client,
        "Member Permission Company",
        "member@example.com"
    )
    assert registration.status_code == 201

    assert login_company(client, "member@example.com").status_code == 200

    agent = create_company_agent(client, "MEMBER-001")
    assert agent.status_code == 201

    initial_message = client.post(
        "/api/company/agents/MEMBER-001/messages",
        json={"body": "Existing message for read-only test."},
    )
    assert initial_message.status_code == 201

    db = SessionLocal()
    try:
        company_user = db.query(CompanyUser).filter(
            CompanyUser.email == "member@example.com"
        ).one()
        company_user.role = "member"
        db.commit()
    finally:
        db.close()

    # Members can read their company's agents and related data.
    assert client.get("/api/company/agents").status_code == 200
    assert client.get("/api/company/agents/MEMBER-001").status_code == 200
    assert client.get(
        "/api/company/agents/MEMBER-001/locations"
    ).status_code == 200

    messages = client.get(
        "/api/company/agents/MEMBER-001/messages"
    )
    assert messages.status_code == 200
    assert len(messages.json()) == 1

    # Members cannot create agents or send messages.
    create_response = create_company_agent(client, "MEMBER-002")
    assert create_response.status_code == 403
    assert create_response.json()["detail"] == (
        "Insufficient company permissions."
    )

    message_response = client.post(
        "/api/company/agents/MEMBER-001/messages",
        json={"body": "This should be rejected."},
    )
    assert message_response.status_code == 403

    client.close()


def test_company_admin_can_create_agents_and_send_messages(test_environment):
    client, SessionLocal = test_environment

    registration = register_company(
        client,
        "Admin Permission Company",
        "admin@example.com"
    )
    assert registration.status_code == 201

    assert login_company(client, "admin@example.com").status_code == 200

    db = SessionLocal()
    try:
        company_user = db.query(CompanyUser).filter(
            CompanyUser.email == "admin@example.com"
        ).one()
        company_user.role = "admin"
        db.commit()
    finally:
        db.close()

    agent = create_company_agent(client, "ADMIN-001")
    assert agent.status_code == 201

    message = client.post(
        "/api/company/agents/ADMIN-001/messages",
        json={"body": "Message sent by company admin."},
    )
    assert message.status_code == 201
    assert message.json()["body"] == "Message sent by company admin."

    listed = client.get("/api/company/agents")
    assert listed.status_code == 200
    assert [item["agent_code"] for item in listed.json()] == ["ADMIN-001"]

    client.close()

def test_company_agent_write_routes_enforce_same_origin(test_environment):
    client, _ = test_environment

    registration = register_company(
        client,
        "Origin Protection Company",
        "origin-owner@example.com",
    )
    assert registration.status_code == 201

    login = login_company(client, "origin-owner@example.com")
    assert login.status_code == 200

    rejected_creation = client.post(
        "/api/company/agents",
        headers={"Origin": "https://attacker.example"},
        json={
            "agent_code": "ORIGIN-001",
            "name": "Origin Test Agent",
        },
    )

    assert rejected_creation.status_code == 403

    accepted_creation = client.post(
        "/api/company/agents",
        headers={"Origin": "http://testserver"},
        json={
            "agent_code": "ORIGIN-001",
            "name": "Origin Test Agent",
        },
    )

    assert accepted_creation.status_code == 201

    rejected_message = client.post(
        "/api/company/agents/ORIGIN-001/messages",
        headers={"Origin": "https://attacker.example"},
        json={"body": "This message must be rejected."},
    )

    assert rejected_message.status_code == 403

    accepted_message = client.post(
        "/api/company/agents/ORIGIN-001/messages",
        headers={"Origin": "http://testserver"},
        json={"body": "This message should be accepted."},
    )

    assert accepted_message.status_code == 201





def test_company_owner_can_rotate_device_token_and_old_token_is_rejected(
    test_environment
):
    company_client, SessionLocal = test_environment
    device_client = type(company_client)(company_client.app)

    try:
        registration = register_company(
            company_client,
            "Token Rotation Company",
            "rotation@example.com",
        )
        assert registration.status_code == 201

        assert login_company(
            company_client,
            "rotation@example.com",
        ).status_code == 200

        created = create_company_agent(company_client, "ROTATE-001")
        assert created.status_code == 201

        old_token = created.json()["device_token"]
        agent_id = created.json()["id"]

        first_upload = device_client.post(
            "/api/agents/ROTATE-001/locations",
            headers={"Authorization": f"Bearer {old_token}"},
            json={
                "client_request_id": "a1a1a1a1-1111-4111-8111-111111111111",
                "latitude": 60.0,
                "longitude": 11.0,
            },
        )
        assert first_upload.status_code == 201

        # A foreign Origin must be rejected.
        rejected_rotation = company_client.post(
            "/api/company/agents/ROTATE-001/rotate-token",
            headers={"Origin": "https://attacker.example"},
        )
        assert rejected_rotation.status_code == 403

        # The company owner can rotate the token.
        rotated = company_client.post(
            "/api/company/agents/ROTATE-001/rotate-token",
        )
        assert rotated.status_code == 200

        data = rotated.json()
        new_token = data["device_token"]

        assert new_token
        assert new_token != old_token
        assert data["id"] == agent_id
        assert data["agent_code"] == "ROTATE-001"
        assert "device_token_hash" not in rotated.text

        # The previous token must no longer authenticate.
        old_token_upload = device_client.post(
            "/api/agents/ROTATE-001/locations",
            headers={"Authorization": f"Bearer {old_token}"},
            json={
                "client_request_id": "b2b2b2b2-2222-4222-8222-222222222222",
                "latitude": 60.1,
                "longitude": 11.1,
            },
        )
        assert old_token_upload.status_code == 401

        # The new token must authenticate successfully.
        new_token_upload = device_client.post(
            "/api/agents/ROTATE-001/locations",
            headers={"Authorization": f"Bearer {new_token}"},
            json={
                "client_request_id": "c3c3c3c3-3333-4333-8333-333333333333",
                "latitude": 60.2,
                "longitude": 11.2,
            },
        )
        assert new_token_upload.status_code == 201

        db = SessionLocal()
        try:
            stored_agent = db.query(Agent).filter(
                Agent.agent_code == "ROTATE-001"
            ).one()

            expected_hash = hashlib.sha256(
                new_token.encode("utf-8")
            ).hexdigest()

            assert stored_agent.id == agent_id
            assert stored_agent.device_token_hash == expected_hash
            assert stored_agent.device_token_hash != new_token

            # Rotation must not delete existing GPS history.
            assert db.query(Location).filter(
                Location.agent_id == agent_id
            ).count() == 2
        finally:
            db.close()

    finally:
        device_client.close()


def test_company_cannot_rotate_another_company_agent_token(test_environment):
    client_a, _ = test_environment
    client_b = type(client_a)(client_a.app)

    try:
        assert register_company(
            client_a,
            "Rotation Company Alpha",
            "rotation-alpha@example.com",
        ).status_code == 201

        assert register_company(
            client_b,
            "Rotation Company Beta",
            "rotation-beta@example.com",
        ).status_code == 201

        assert login_company(
            client_a,
            "rotation-alpha@example.com",
        ).status_code == 200

        assert login_company(
            client_b,
            "rotation-beta@example.com",
        ).status_code == 200

        created = create_company_agent(client_a, "ROTATE-ALPHA-001")
        assert created.status_code == 201

        rejected = client_b.post(
            "/api/company/agents/ROTATE-ALPHA-001/rotate-token",
        )

        assert rejected.status_code == 404

    finally:
        client_b.close()


def test_company_member_cannot_rotate_device_token(test_environment):
    client, SessionLocal = test_environment

    registration = register_company(
        client,
        "Rotation Member Company",
        "rotation-member@example.com",
    )
    assert registration.status_code == 201

    assert login_company(
        client,
        "rotation-member@example.com",
    ).status_code == 200

    created = create_company_agent(client, "ROTATE-MEMBER-001")
    assert created.status_code == 201

    db = SessionLocal()
    try:
        company_user = db.query(CompanyUser).filter(
            CompanyUser.email == "rotation-member@example.com"
        ).one()
        company_user.role = "member"
        db.commit()
    finally:
        db.close()

    rejected = client.post(
        "/api/company/agents/ROTATE-MEMBER-001/rotate-token",
    )

    assert rejected.status_code == 403


def test_company_admin_can_rotate_device_token(test_environment):
    client, SessionLocal = test_environment

    registration = register_company(
        client,
        "Rotation Admin Company",
        "rotation-admin@example.com",
    )
    assert registration.status_code == 201

    assert login_company(
        client,
        "rotation-admin@example.com",
    ).status_code == 200

    created = create_company_agent(client, "ROTATE-ADMIN-001")
    assert created.status_code == 201

    db = SessionLocal()
    try:
        company_user = db.query(CompanyUser).filter(
            CompanyUser.email == "rotation-admin@example.com"
        ).one()
        company_user.role = "admin"
        db.commit()
    finally:
        db.close()

    rotated = client.post(
        "/api/company/agents/ROTATE-ADMIN-001/rotate-token",
    )

    assert rotated.status_code == 200
    assert rotated.json()["device_token"]
    assert rotated.json()["id"] == created.json()["id"]
