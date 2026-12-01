import base64
import hashlib

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from app import models
from app.database import Base, get_db
from app.main import app


TEST_PASSWORD = "GPS-Tracker-Test-Password-2026"


def create_test_password_hash(password):
    salt = bytes(range(16))
    iterations = 600_000

    derived_key = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations
    )

    salt_text = base64.urlsafe_b64encode(salt).decode("ascii")
    hash_text = base64.urlsafe_b64encode(derived_key).decode("ascii")

    return f"pbkdf2_sha256${iterations}${salt_text}${hash_text}"


@pytest.fixture
def test_environment(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "ADMIN_PASSWORD_HASH",
        create_test_password_hash(TEST_PASSWORD)
    )
    monkeypatch.setenv("NODE_ENV", "development")

    database_path = tmp_path / "gps_test.db"

    test_engine = create_engine(
        f"sqlite:///{database_path.as_posix()}",
        connect_args={"check_same_thread": False},
        poolclass=NullPool
    )

    Base.metadata.create_all(bind=test_engine)

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine
    )

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    # Do not enter TestClient as a context manager here.
    # That prevents the production database lifespan migration
    # from running during these isolated tests.
    client = TestClient(app)

    yield client, TestingSessionLocal

    client.close()
    app.dependency_overrides.clear()
    test_engine.dispose()
