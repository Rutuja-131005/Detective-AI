from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ActionResponse
from app.schemas.user import UserRead

SelfRegisterRole = Literal["ANALYST", "LEAD_DETECTIVE", "VIEWER"]


class AuthRegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    username: str = Field(min_length=2, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    full_name: str = Field(min_length=1, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    role: SelfRegisterRole = "ANALYST"


class AuthLoginRequest(BaseModel):
    identifier: str = Field(min_length=2, max_length=255, description="Username or email")
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserRead


class LogoutResponse(ActionResponse):
    pass
