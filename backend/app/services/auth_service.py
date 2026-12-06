"""Authentication business logic: registration, login, and token revocation."""

from datetime import datetime, timezone

from fastapi import status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.security import (
    create_access_token,
    hash_password,
    revoke_token,
    verify_password,
)
from app.models.user import User
from app.schemas.auth import AuthLoginRequest, AuthRegisterRequest, TokenResponse
from app.schemas.user import UserRead


def register_user(db: Session, payload: AuthRegisterRequest, settings: Settings) -> TokenResponse:
    """Register a new investigator/analyst user and issue an initial access token."""
    normalized_email = payload.email.strip().lower()
    normalized_username = payload.username.strip()

    existing = db.scalar(
        select(User).where(
            or_(
                User.email == normalized_email,
                User.username == normalized_username,
            )
        )
    )
    if existing is not None:
        raise AppError(
            message="An account with this email or username already exists.",
            status_code=status.HTTP_409_CONFLICT,
            code="USER_ALREADY_EXISTS",
        )

    user = User(
        email=normalized_email,
        username=normalized_username,
        full_name=payload.full_name.strip(),
        role=payload.role,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token, _jti, expires_at = create_access_token(user.id, user.role, settings)
    return TokenResponse(
        access_token=token,
        expires_at=expires_at,
        user=UserRead.model_validate(user),
    )


def login_user(db: Session, payload: AuthLoginRequest, settings: Settings) -> TokenResponse:
    """Authenticate by username or email and return a signed JWT bearer token."""
    identifier = payload.identifier.strip()
    user = db.scalar(
        select(User).where(
            User.deleted_at.is_(None),
            or_(
                User.email == identifier.lower(),
                User.username == identifier,
            ),
        )
    )
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise AppError(
            message="Invalid username/email or password.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_CREDENTIALS",
        )

    token, _jti, expires_at = create_access_token(user.id, user.role, settings)
    return TokenResponse(
        access_token=token,
        expires_at=expires_at,
        user=UserRead.model_validate(user),
    )


def logout_user(token_payload: dict, db: Session | None = None) -> None:
    """Revoke the current JWT token identifier until its expiration."""
    jti = token_payload.get("jti")
    if not jti:
        raise AppError(
            message="Token missing jti claim.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_TOKEN",
        )
    exp = token_payload.get("exp")
    expires_at = (
        datetime.fromtimestamp(exp, tz=timezone.utc)
        if isinstance(exp, (int, float))
        else None
    )
    revoke_token(str(jti), expires_at=expires_at, db=db)
