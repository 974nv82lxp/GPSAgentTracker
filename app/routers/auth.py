import base64
import hashlib
import hmac
import os
import secrets
import time
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AdminSession
from app.security import require_same_origin

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(dotenv_path=PROJECT_ROOT / ".env")

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

COOKIE_NAME = "gps_admin_session"
SESSION_DURATION = 8 * 60 * 60


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=1024)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_admin_password(password: str) -> bool:
    stored_hash = os.getenv("ADMIN_PASSWORD_HASH", "").strip()

    if not stored_hash:
        raise HTTPException(
            status_code=503,
            detail="Administrator authentication is not configured."
        )

    try:
        algorithm, iterations_text, salt_text, expected_text = stored_hash.split("$")

        if algorithm != "pbkdf2_sha256":
            return False

        iterations = int(iterations_text)

        if not 600_000 <= iterations <= 2_000_000:
            return False

        salt = base64.urlsafe_b64decode(salt_text.encode("ascii"))
        expected_hash = base64.urlsafe_b64decode(expected_text.encode("ascii"))

        if len(salt) != 16 or len(expected_hash) != 32:
            return False

        actual_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            iterations
        )

        return hmac.compare_digest(actual_hash, expected_hash)

    except (ValueError, TypeError, UnicodeError):
        return False


def require_admin(
    request: Request,
    db: Session = Depends(get_db)
) -> AdminSession:
    token = request.cookies.get(COOKIE_NAME)

    if not token:
        raise HTTPException(status_code=401, detail="Administrator login required.")

    token_hash = hash_session_token(token)
    now = int(time.time())

    admin_session = db.query(AdminSession).filter(
        AdminSession.token_hash == token_hash
    ).first()

    if not admin_session:
        raise HTTPException(status_code=401, detail="Invalid administrator session.")

    if admin_session.expires_at <= now:
        db.delete(admin_session)
        db.commit()
        raise HTTPException(status_code=401, detail="Administrator session expired.")

    return admin_session


@router.post("/login")
def login(
    payload: LoginRequest,
    response: Response,
    origin_check: None = Depends(require_same_origin),
    db: Session = Depends(get_db)
):
    if not verify_admin_password(payload.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid administrator password."
        )

    now = int(time.time())

    db.query(AdminSession).filter(
        AdminSession.expires_at <= now
    ).delete(synchronize_session=False)

    token = secrets.token_urlsafe(32)

    admin_session = AdminSession(
        token_hash=hash_session_token(token),
        created_at=now,
        expires_at=now + SESSION_DURATION
    )

    db.add(admin_session)
    db.commit()

    secure_cookie = os.getenv("NODE_ENV", "").lower() == "production"

    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=SESSION_DURATION,
        httponly=True,
        secure=secure_cookie,
        samesite="lax",
        path="/"
    )

    return {"authenticated": True, "expires_in": SESSION_DURATION}


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    origin_check: None = Depends(require_same_origin),
    db: Session = Depends(get_db)
):
    token = request.cookies.get(COOKIE_NAME)

    if token:
        db.query(AdminSession).filter(
            AdminSession.token_hash == hash_session_token(token)
        ).delete(synchronize_session=False)
        db.commit()

    secure_cookie = os.getenv("NODE_ENV", "").lower() == "production"

    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        httponly=True,
        secure=secure_cookie,
        samesite="lax"
    )

    return {"authenticated": False}


@router.get("/me")
def current_admin(
    admin_session: AdminSession = Depends(require_admin)
):
    return {
        "authenticated": True,
        "expires_at": admin_session.expires_at
    }
