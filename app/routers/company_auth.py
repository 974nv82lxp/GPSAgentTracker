import base64
import hashlib
import hmac
import os
import re
import secrets
import time
import unicodedata
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Company, CompanySession, CompanyUser

router = APIRouter(prefix="/api/company-auth", tags=["Company Authentication"])

COOKIE_NAME = "gps_company_session"
SESSION_DURATION = 8 * 60 * 60
PASSWORD_ITERATIONS = 600_000


class CompanyRegisterRequest(BaseModel):
    company_name: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("company_name")
    @classmethod
    def normalize_company_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Company name must contain at least 2 characters.")
        return value

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        value = value.strip().lower()

        if (
            len(value) > 254
            or value.count("@") != 1
            or any(character.isspace() for character in value)
        ):
            raise ValueError("Enter a valid email address.")

        local_part, domain = value.rsplit("@", 1)

        if (
            not local_part
            or len(local_part) > 64
            or "." not in domain
            or domain.startswith(".")
            or domain.endswith(".")
        ):
            raise ValueError("Enter a valid email address.")

        return value


class CompanyLoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)

    derived_key = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_ITERATIONS,
        dklen=32
    )

    salt_text = base64.urlsafe_b64encode(salt).decode("ascii")
    hash_text = base64.urlsafe_b64encode(derived_key).decode("ascii")

    return (
        f"pbkdf2_sha256${PASSWORD_ITERATIONS}"
        f"${salt_text}${hash_text}"
    )


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations_text, salt_text, expected_text = (
            stored_hash.split("$")
        )

        if algorithm != "pbkdf2_sha256":
            return False

        iterations = int(iterations_text)

        if not 600_000 <= iterations <= 2_000_000:
            return False

        salt = base64.urlsafe_b64decode(salt_text.encode("ascii"))
        expected_hash = base64.urlsafe_b64decode(
            expected_text.encode("ascii")
        )

        if len(salt) != 16 or len(expected_hash) != 32:
            return False

        actual_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            iterations,
            dklen=32
        )

        return hmac.compare_digest(actual_hash, expected_hash)

    except (ValueError, TypeError, UnicodeError):
        return False


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_company_slug(name: str, db: Session) -> str:
    normalized = unicodedata.normalize("NFKD", name)
    ascii_name = normalized.encode("ascii", "ignore").decode("ascii")
    base = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    base = base[:60].strip("-") or "company"

    slug = base
    suffix = 2

    while db.query(Company.id).filter(Company.slug == slug).first():
        slug = f"{base[:75]}-{suffix}"
        suffix += 1

    return slug


def set_company_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=SESSION_DURATION,
        httponly=True,
        secure=os.getenv("NODE_ENV", "").lower() == "production",
        samesite="lax",
        path="/"
    )


def require_same_origin(request: Request) -> None:
    """
    Protect cookie-authenticated company write endpoints from cross-origin
    browser requests. Requests without Origin remain compatible with
    non-browser API clients.
    """
    fetch_site = request.headers.get("sec-fetch-site", "").lower()

    if fetch_site == "cross-site":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-origin request rejected."
        )

    origin = request.headers.get("origin")

    if origin is None:
        return

    try:
        origin_parts = urlsplit(origin)
        request_parts = urlsplit(str(request.base_url))

        if (
            origin_parts.scheme not in ("http", "https")
            or not origin_parts.hostname
            or origin_parts.username is not None
            or origin_parts.password is not None
            or origin_parts.path != ""
            or origin_parts.query
            or origin_parts.fragment
        ):
            raise ValueError("Invalid Origin header.")

        expected_scheme = request_parts.scheme
        expected_host = request_parts.hostname
        expected_port = request_parts.port
        actual_scheme = origin_parts.scheme
        actual_host = origin_parts.hostname
        actual_port = origin_parts.port

        if expected_port is None:
            expected_port = 443 if expected_scheme == "https" else 80

        if actual_port is None:
            actual_port = 443 if actual_scheme == "https" else 80

        if (
            actual_scheme != expected_scheme
            or actual_host.lower() != expected_host.lower()
            or actual_port != expected_port
        ):
            raise ValueError("Origin does not match request origin.")

    except (ValueError, AttributeError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-origin request rejected."
        )


def require_company_user(
    request: Request,
    db: Session = Depends(get_db)
) -> CompanyUser:
    token = request.cookies.get(COOKIE_NAME)

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Company login required."
        )

    session = db.query(CompanySession).filter(
        CompanySession.token_hash == hash_session_token(token)
    ).first()

    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid company session."
        )

    if session.expires_at <= int(time.time()):
        db.delete(session)
        db.commit()

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Company session expired."
        )

    company_user = db.query(CompanyUser).filter(
        CompanyUser.id == session.company_user_id
    ).first()

    if (
        not company_user
        or not company_user.is_active
        or not company_user.company
        or company_user.company.status != "active"
    ):
        db.delete(session)
        db.commit()

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Company account is inactive."
        )

    return company_user


def require_company_roles(*allowed_roles: str):
    allowed = frozenset(allowed_roles)

    def role_dependency(
        company_user: CompanyUser = Depends(require_company_user)
    ) -> CompanyUser:
        if company_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient company permissions."
            )

        return company_user

    return role_dependency


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_company(
    payload: CompanyRegisterRequest,
    origin_check: None = Depends(require_same_origin),
    db: Session = Depends(get_db)
):
    email = payload.email

    existing_user = db.query(CompanyUser).filter(
        CompanyUser.email == email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists."
        )

    company = Company(
        name=payload.company_name,
        slug=create_company_slug(payload.company_name, db),
        status="active"
    )

    company_user = CompanyUser(
        email=email,
        password_hash=hash_password(payload.password),
        role="owner",
        is_active=True
    )

    company.users.append(company_user)
    db.add(company)

    try:
        db.commit()
        db.refresh(company)
        db.refresh(company_user)

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The company or email could not be registered. Please try again."
        )

    return {
        "registered": True,
        "company": {
            "id": company.id,
            "name": company.name,
            "slug": company.slug
        },
        "user": {
            "id": company_user.id,
            "email": company_user.email,
            "role": company_user.role
        }
    }


@router.post("/login")
def login_company(
    payload: CompanyLoginRequest,
    response: Response,
    origin_check: None = Depends(require_same_origin),
    db: Session = Depends(get_db)
):
    company_user = db.query(CompanyUser).filter(
        CompanyUser.email == payload.email
    ).first()

    if (
        not company_user
        or not verify_password(payload.password, company_user.password_hash)
        or not company_user.is_active
        or not company_user.company
        or company_user.company.status != "active"
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password."
        )

    token = secrets.token_urlsafe(32)
    now = int(time.time())

    company_session = CompanySession(
        company_user_id=company_user.id,
        token_hash=hash_session_token(token),
        created_at=now,
        expires_at=now + SESSION_DURATION
    )

    db.add(company_session)
    db.commit()

    set_company_cookie(response, token)

    return {
        "authenticated": True,
        "expires_in": SESSION_DURATION
    }


@router.post("/logout")
def logout_company(
    request: Request,
    response: Response,
    origin_check: None = Depends(require_same_origin),
    db: Session = Depends(get_db)
):
    token = request.cookies.get(COOKIE_NAME)

    if token:
        db.query(CompanySession).filter(
            CompanySession.token_hash == hash_session_token(token)
        ).delete(synchronize_session=False)
        db.commit()

    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        httponly=True,
        secure=os.getenv("NODE_ENV", "").lower() == "production",
        samesite="lax"
    )

    return {"authenticated": False}


@router.get("/me")
def current_company_user(
    company_user: CompanyUser = Depends(require_company_user)
):
    return {
        "authenticated": True,
        "company": {
            "id": company_user.company.id,
            "name": company_user.company.name,
            "slug": company_user.company.slug
        },
        "user": {
            "id": company_user.id,
            "email": company_user.email,
            "role": company_user.role
        }
    }
