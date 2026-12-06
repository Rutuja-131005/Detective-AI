import os
from collections.abc import Generator
from pathlib import Path
from typing import Any, Callable, Dict

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.config import Settings, get_settings
from app.core.security import clear_revoked_tokens
from app.database.base import Base
from app.database.session import get_db
from app.main import create_app


def _enable_sqlite_fk(dbapi_connection: Any, _connection_record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


@pytest.fixture(scope="function")
def db_session() -> Generator[Session, None, None]:
    test_engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        execution_options={"schema_translate_map": {"evaluation": None}},
        poolclass=StaticPool,
        future=True,
    )
    event.listen(test_engine, "connect", _enable_sqlite_fk)
    Base.metadata.create_all(bind=test_engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


@pytest.fixture(scope="function")
def client(db_session: Session, tmp_path: Path) -> Generator[TestClient, None, None]:
    clear_revoked_tokens()
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        APP_ENV="test",
        DATABASE_URL="sqlite+pysqlite:///:memory:",
        CORS_ORIGINS="http://localhost:3000,http://localhost:5173",
        UPLOAD_DIR=str(upload_dir),
        MAX_UPLOAD_BYTES=1024 * 1024,
        JWT_SECRET_KEY="test-only-jwt-secret-key-at-least-32-bytes",
        REQUIRE_AUTH=True,
        ENABLE_LOCAL_AI_FALLBACK=False,
        GEMINI_API_KEY=None,
        OPENAI_API_KEY=None,
    )
    app = create_app(settings_override=settings)

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    def override_get_settings() -> Settings:
        return settings

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    clear_revoked_tokens()


@pytest.fixture(scope="function")
def register_and_login(client: TestClient) -> Callable[..., Dict[str, Any]]:
    """Helper fixture to register a user and return {'headers': ..., 'user': ..., 'token': ...}."""

    def _create(
        username: str = "detective_a",
        email: str | None = None,
        role: str = "LEAD_DETECTIVE",
        password: str = "StrongPass123!",
    ) -> Dict[str, Any]:
        resp = client.post(
            "/api/auth/register",
            json={
                "email": email or f"{username}@aidetective.local",
                "username": username,
                "full_name": f"User {username}",
                "password": password,
                "role": role,
            },
        )
        assert resp.status_code == 201, resp.text
        data = resp.json()
        return {
            "token": data["access_token"],
            "user": data["user"],
            "headers": {"Authorization": f"Bearer {data['access_token']}"},
        }

    return _create
