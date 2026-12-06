"""Authentication security utilities: password hashing, JWT tokens, and revocation."""

from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Any, Dict
from uuid import uuid4

import bcrypt
from jose import JWTError, jwt
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.user import RevokedToken

_REVOKED_TOKENS_LOCK = Lock()
_REVOKED_TOKENS: Dict[str, datetime] = {}


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not password_hash or password_hash.startswith("!"):
        return False
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(
    subject_user_id: str,
    role: str,
    settings: Settings,
    expires_delta: timedelta | None = None,
) -> tuple[str, str, datetime]:
    """Create a signed JWT access token returning (token, jti, expires_at)."""
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    jti = uuid4().hex
    payload: Dict[str, Any] = {
        "sub": subject_user_id,
        "role": role,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, jti, expire


def decode_access_token(token: str, settings: Settings) -> Dict[str, Any]:
    """Decode and validate a JWT access token; raises JWTError on failure."""
    return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])


def revoke_token(jti: str, expires_at: datetime | None = None, db: Session | None = None) -> None:
    """Record a token JTI as revoked in memory and persistently in database when available."""
    now = datetime.now(timezone.utc)
    resolved_exp = expires_at or (now + timedelta(hours=24))
    with _REVOKED_TOKENS_LOCK:
        expired_keys = [key for key, exp in _REVOKED_TOKENS.items() if exp <= now]
        for key in expired_keys:
            _REVOKED_TOKENS.pop(key, None)
        _REVOKED_TOKENS[jti] = resolved_exp

    if db is not None:
        try:
            db.execute(delete(RevokedToken).where(RevokedToken.expires_at <= now))
            if db.get(RevokedToken, jti) is None:
                db.add(RevokedToken(jti=jti, revoked_at=now, expires_at=resolved_exp))
            db.commit()
        except Exception:
            db.rollback()


def is_token_revoked(jti: str, db: Session | None = None) -> bool:
    """Check whether a token JTI has been revoked via logout (in-memory + DB store)."""
    with _REVOKED_TOKENS_LOCK:
        if jti in _REVOKED_TOKENS:
            return True

    if db is not None:
        try:
            row = db.get(RevokedToken, jti)
            if row is not None:
                with _REVOKED_TOKENS_LOCK:
                    _REVOKED_TOKENS[jti] = row.expires_at
                return True
        except Exception:
            return False
    return False


def clear_revoked_tokens() -> None:
    """Clear in-memory token revocation store (intended for test isolation)."""
    with _REVOKED_TOKENS_LOCK:
        _REVOKED_TOKENS.clear()


__all__ = [
    "JWTError",
    "clear_revoked_tokens",
    "create_access_token",
    "decode_access_token",
    "hash_password",
    "is_token_revoked",
    "revoke_token",
    "verify_password",
]
