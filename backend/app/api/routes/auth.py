from typing import Tuple

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_token_credentials
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AuthLoginRequest,
    AuthRegisterRequest,
    LogoutResponse,
    TokenResponse,
)
from app.schemas.user import UserRead
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register Investigator Account",
    description="Create a new user account and issue a signed JWT bearer token.",
)
def register(
    payload: AuthRegisterRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    return auth_service.register_user(db, payload, settings)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Login",
    description="Authenticate using username or email and password to obtain a JWT bearer token.",
)
def login(
    payload: AuthLoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    return auth_service.login_user(db, payload, settings)


@router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Logout",
    description="Revoke the active JWT bearer token so it can no longer be used.",
)
def logout(
    token_data: Tuple[str, dict] = Depends(get_token_credentials),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LogoutResponse:
    _raw_token, payload = token_data
    auth_service.logout_user(payload, db=db)
    return LogoutResponse(ok=True, message="Logged out successfully.")


@router.get(
    "/me",
    response_model=UserRead,
    summary="Get Current User",
    description="Return the profile of the currently authenticated user.",
)
def get_me(current_user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(current_user)
