from typing import Optional

from pydantic import BaseModel, Field

from app.models.enums import UserRole
from app.schemas.common import SoftDeleteSchema, TimestampSchema


class UserCreate(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    email: str = Field(min_length=5, max_length=255)
    username: str = Field(min_length=2, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    full_name: str = Field(min_length=1, max_length=160)
    role: UserRole = UserRole.ANALYST
    password_hash: str = Field(min_length=8, max_length=255)
    is_active: bool = True


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    role: Optional[UserRole] = None
    is_active: Optional[bool] = None


class UserRead(TimestampSchema, SoftDeleteSchema):
    id: str
    email: str
    username: str
    full_name: str
    role: UserRole
    is_active: bool
