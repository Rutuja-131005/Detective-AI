"""Reusable FastAPI dependencies for auth, pagination, and case-level permissions."""

from datetime import datetime, timezone
from typing import Tuple

from fastapi import Depends, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.security import decode_access_token, is_token_revoked
from app.database.session import get_db
from app.models.case import Case
from app.models.enums import UserRole
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


class PaginationParams:
    """Validated pagination query parameters."""

    def __init__(
        self,
        page: int = Query(default=1, ge=1, description="1-based page number"),
        page_size: int = Query(
            default=20,
            ge=1,
            le=100,
            description="Items per page (1-100)",
        ),
    ) -> None:
        self.page = page
        self.page_size = page_size
        self.offset = (page - 1) * page_size


def _get_or_create_local_user(db: Session) -> User:
    """Return a default open-workspace investigator account when authentication is disabled."""
    default_id = "USR-LOCAL-DETECTIVE"
    user = db.get(User, default_id)
    if user is None:
        user = User(
            id=default_id,
            email="investigator@aidetective.local",
            username="investigator",
            full_name="Lead Investigator",
            role=UserRole.ADMIN.value,
            password_hash="!open-workspace-no-auth",
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def get_token_credentials(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> Tuple[str, dict]:
    """Extract and decode JWT credentials from Authorization header (or bypass when auth is disabled)."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        if not settings.require_auth:
            return "", {"sub": "USR-LOCAL-DETECTIVE", "bypass": True}
        raise AppError(
            message="Authentication credentials were not provided.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="AUTHENTICATION_REQUIRED",
        )
    try:
        payload = decode_access_token(credentials.credentials, settings)
    except JWTError as exc:
        raise AppError(
            message="Invalid or expired authentication token.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_TOKEN",
        ) from exc

    jti = payload.get("jti")
    if not jti or is_token_revoked(str(jti), db=db):
        raise AppError(
            message="Authentication token has been revoked.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="TOKEN_REVOKED",
        )

    exp = payload.get("exp")
    if isinstance(exp, (int, float)) and datetime.fromtimestamp(exp, tz=timezone.utc) <= datetime.now(timezone.utc):
        raise AppError(
            message="Authentication token has expired.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="TOKEN_EXPIRED",
        )

    return credentials.credentials, payload


def get_current_user(
    token_data: Tuple[str, dict] = Depends(get_token_credentials),
    db: Session = Depends(get_db),
) -> User:
    """Resolve the active, non-deleted authenticated User from the bearer token or open workspace."""
    _raw_token, payload = token_data
    if payload.get("bypass"):
        return _get_or_create_local_user(db)
    user_id = payload.get("sub")
    if not user_id:
        raise AppError(
            message="Token payload is missing subject claim.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_TOKEN",
        )

    user = db.get(User, str(user_id))
    if user is None or user.deleted_at is not None or not user.is_active:
        raise AppError(
            message="Authenticated user account is inactive or no longer exists.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="USER_INACTIVE",
        )
    return user


def require_case_access(
    db: Session,
    case_id: str,
    current_user: User,
    *,
    write: bool = False,
) -> Case:
    """Load an active Case and enforce case-level ownership/role permissions."""
    case = db.get(Case, case_id)
    if case is None or case.deleted_at is not None:
        raise AppError(
            message=f"Case '{case_id}' was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="CASE_NOT_FOUND",
        )

    if current_user.role == UserRole.ADMIN.value:
        return case
    if case.owner_id == current_user.id:
        return case
    if not write and current_user.role == UserRole.REVIEWER.value:
        return case

    raise AppError(
        message="You do not have permission to access this case.",
        status_code=status.HTTP_403_FORBIDDEN,
        code="CASE_ACCESS_DENIED",
    )
