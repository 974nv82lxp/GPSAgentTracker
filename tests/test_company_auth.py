from app.models import Company, CompanySession, CompanyUser
from app.routers.company_auth import (
    COOKIE_NAME,
    hash_session_token,
    verify_password,
)


PASSWORD = "  Strong-Company-Password-2026  "


def register_company(client, email="owner@example.com", password=PASSWORD):
    return client.post(
        "/api/company-auth/register",
        json={
            "company_name": "  Example GPS Company  ",
            "email": email,
            "password": password,
        },
    )


def test_company_registration_creates_owner(test_environment):
    client, SessionLocal = test_environment

    response = register_company(client)

    assert response.status_code == 201

    data = response.json()

    assert data["registered"] is True
    assert data["company"]["name"] == "Example GPS Company"
    assert data["company"]["slug"] == "example-gps-company"
    assert data["user"]["email"] == "owner@example.com"
    assert data["user"]["role"] == "owner"

    assert "password" not in data["user"]
    assert "password_hash" not in data["user"]

    db = SessionLocal()
    try:
        company_user = db.query(CompanyUser).filter(
            CompanyUser.email == "owner@example.com"
        ).one()

        assert company_user.role == "owner"
        assert company_user.is_active is True
        assert company_user.company.name == "Example GPS Company"
        assert company_user.password_hash != PASSWORD
        assert verify_password(PASSWORD, company_user.password_hash)

        assert db.query(Company).count() == 1
        assert db.query(CompanySession).count() == 0
    finally:
        db.close()


def test_company_registration_rejects_duplicate_email(test_environment):
    client, SessionLocal = test_environment

    first = register_company(client, "owner@example.com")
    second = register_company(client, "OWNER@EXAMPLE.COM")

    assert first.status_code == 201
    assert second.status_code == 409

    db = SessionLocal()
    try:
        assert db.query(CompanyUser).count() == 1
        assert db.query(Company).count() == 1
    finally:
        db.close()


def test_company_login_me_and_logout(test_environment):
    client, SessionLocal = test_environment

    registration = register_company(client)
    assert registration.status_code == 201

    login = client.post(
        "/api/company-auth/login",
        json={
            "email": " OWNER@EXAMPLE.COM ",
            "password": PASSWORD,
        },
    )

    assert login.status_code == 200
    assert login.json()["authenticated"] is True
    assert COOKIE_NAME in client.cookies

    raw_token = client.cookies.get(COOKIE_NAME)
    assert raw_token

    set_cookie_header = login.headers.get("set-cookie", "").lower()
    assert "httponly" in set_cookie_header
    assert "samesite=lax" in set_cookie_header

    db = SessionLocal()
    try:
        sessions = db.query(CompanySession).all()

        assert len(sessions) == 1
        assert sessions[0].token_hash == hash_session_token(raw_token)
        assert sessions[0].token_hash != raw_token
    finally:
        db.close()

    current = client.get("/api/company-auth/me")

    assert current.status_code == 200
    assert current.json()["authenticated"] is True
    assert current.json()["company"]["name"] == "Example GPS Company"
    assert current.json()["user"]["email"] == "owner@example.com"
    assert current.json()["user"]["role"] == "owner"

    logout = client.post("/api/company-auth/logout")

    assert logout.status_code == 200
    assert logout.json()["authenticated"] is False

    current_after_logout = client.get("/api/company-auth/me")
    assert current_after_logout.status_code == 401

    db = SessionLocal()
    try:
        assert db.query(CompanySession).count() == 0
    finally:
        db.close()


def test_company_login_rejects_wrong_password(test_environment):
    client, _ = test_environment

    registration = register_company(client)
    assert registration.status_code == 201

    response = client.post(
        "/api/company-auth/login",
        json={
            "email": "owner@example.com",
            "password": "Definitely-Wrong-Password",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password."
    assert COOKIE_NAME not in client.cookies


def test_inactive_company_cannot_login(test_environment):
    client, SessionLocal = test_environment

    registration = register_company(client)
    assert registration.status_code == 201

    db = SessionLocal()
    try:
        company = db.query(Company).one()
        company.status = "inactive"
        db.commit()
    finally:
        db.close()

    response = client.post(
        "/api/company-auth/login",
        json={
            "email": "owner@example.com",
            "password": PASSWORD,
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password."


def test_inactive_company_user_cannot_use_existing_session(test_environment):
    client, SessionLocal = test_environment

    registration = register_company(client)
    assert registration.status_code == 201

    login = client.post(
        "/api/company-auth/login",
        json={
            "email": "owner@example.com",
            "password": PASSWORD,
        },
    )

    assert login.status_code == 200

    db = SessionLocal()
    try:
        company_user = db.query(CompanyUser).one()
        company_user.is_active = False
        db.commit()
    finally:
        db.close()

    response = client.get("/api/company-auth/me")

    assert response.status_code == 403
    assert response.json()["detail"] == "Company account is inactive."

    db = SessionLocal()
    try:
        assert db.query(CompanySession).count() == 0
    finally:
        db.close()

def test_company_registration_accepts_matching_origin(test_environment):
    client, _ = test_environment

    response = client.post(
        "/api/company-auth/register",
        headers={"Origin": "http://testserver"},
        json={
            "company_name": "Same Origin Company",
            "email": "same-origin@example.com",
            "password": PASSWORD,
        },
    )

    assert response.status_code == 201


def test_company_registration_rejects_foreign_origin(test_environment):
    client, SessionLocal = test_environment

    response = client.post(
        "/api/company-auth/register",
        headers={"Origin": "https://attacker.example"},
        json={
            "company_name": "Rejected Company",
            "email": "rejected@example.com",
            "password": PASSWORD,
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Cross-origin request rejected."

    db = SessionLocal()
    try:
        assert db.query(Company).count() == 0
        assert db.query(CompanyUser).count() == 0
    finally:
        db.close()


def test_company_login_rejects_foreign_origin(test_environment):
    client, SessionLocal = test_environment

    registration = register_company(client)
    assert registration.status_code == 201

    response = client.post(
        "/api/company-auth/login",
        headers={"Origin": "https://attacker.example"},
        json={
            "email": "owner@example.com",
            "password": PASSWORD,
        },
    )

    assert response.status_code == 403
    assert COOKIE_NAME not in client.cookies

    db = SessionLocal()
    try:
        assert db.query(CompanySession).count() == 0
    finally:
        db.close()


def test_company_logout_rejects_cross_site_fetch(test_environment):
    client, SessionLocal = test_environment

    registration = register_company(client)
    assert registration.status_code == 201

    login = client.post(
        "/api/company-auth/login",
        json={
            "email": "owner@example.com",
            "password": PASSWORD,
        },
    )
    assert login.status_code == 200

    rejected = client.post(
        "/api/company-auth/logout",
        headers={
            "Origin": "http://testserver",
            "Sec-Fetch-Site": "cross-site",
        },
    )

    assert rejected.status_code == 403
    assert COOKIE_NAME in client.cookies

    db = SessionLocal()
    try:
        assert db.query(CompanySession).count() == 1
    finally:
        db.close()

    accepted = client.post(
        "/api/company-auth/logout",
        headers={"Origin": "http://testserver"},
    )

    assert accepted.status_code == 200
    assert accepted.json()["authenticated"] is False


def test_company_registration_rejects_origin_with_path(test_environment):
    client, _ = test_environment

    response = client.post(
        "/api/company-auth/register",
        headers={"Origin": "http://testserver/untrusted-path"},
        json={
            "company_name": "Invalid Origin Company",
            "email": "invalid-origin@example.com",
            "password": PASSWORD,
        },
    )

    assert response.status_code == 403


