"""Tests for security hardening (persistent token revocation, rate limiting, prod secret guard),
open auth-disabled workspace mode, and case connections/findings APIs.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.rate_limit import rate_limiter
from app.core.security import clear_revoked_tokens
from app.main import _validate_runtime_security, create_app


def test_persistent_revoked_token_survives_memory_cache_clear(
    client: TestClient,
    register_and_login,
) -> None:
    user = register_and_login("persist_logout")
    logout_res = client.post("/api/auth/logout", headers=user["headers"])
    assert logout_res.status_code == 200

    # Clear L1 in-memory dict (simulating worker/process restart); DB revoked_tokens row must block reuse
    clear_revoked_tokens()
    me_res = client.get("/api/auth/me", headers=user["headers"])
    assert me_res.status_code == 401
    assert me_res.json()["code"] == "TOKEN_REVOKED"


def test_rate_limiter_enforces_429_on_auth_burst(db_session) -> None:
    from app.database.session import get_db
    from app.core.config import get_settings

    rate_limiter.clear()
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL="sqlite+pysqlite:///:memory:",
        JWT_SECRET_KEY="test-only-jwt-secret-key-at-least-32-bytes",
        RATE_LIMIT_ENABLED=True,
        AUTH_RATE_LIMIT_PER_MINUTE=3,
        REQUIRE_AUTH=True,
    )
    app = create_app(settings_override=settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: settings

    try:
        with TestClient(app) as rl_client:
            for _ in range(3):
                r = rl_client.post(
                    "/api/auth/login",
                    json={"identifier": "nobody", "password": "wrongpassword"},
                )
                assert r.status_code == 401
            blocked = rl_client.post(
                "/api/auth/login",
                json={"identifier": "nobody", "password": "wrongpassword"},
            )
            assert blocked.status_code == 429
            assert blocked.headers.get("Retry-After") is not None
            assert blocked.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
    finally:
        rate_limiter.clear()


def test_production_rejects_insecure_jwt_secret() -> None:
    insecure = Settings(
        APP_ENV="production",
        DATABASE_URL="sqlite+pysqlite:///:memory:",
        JWT_SECRET_KEY="dev-only-insecure-secret-change-in-production-32bytes",
    )
    with pytest.raises(RuntimeError, match="Insecure JWT_SECRET_KEY"):
        _validate_runtime_security(insecure)


def test_open_workspace_mode_and_connections_findings_endpoints(db_session) -> None:
    from app.database.session import get_db
    from app.core.config import get_settings

    open_settings = Settings(
        APP_ENV="development",
        DATABASE_URL="sqlite+pysqlite:///:memory:",
        REQUIRE_AUTH=False,
        ENABLE_LOCAL_AI_FALLBACK=True,
        RATE_LIMIT_ENABLED=False,
        GEMINI_API_KEY=None,
        OPENAI_API_KEY=None,
    )
    app = create_app(settings_override=open_settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: open_settings

    with TestClient(app) as open_client:
        c_res = open_client.post("/api/cases", json={"title": "Open Mode Case"})
        assert c_res.status_code == 201
        cid = c_res.json()["id"]

        s_res = open_client.post(
            f"/api/cases/{cid}/suspects",
            json={"case_id": cid, "name": "Rohan Kulkarni", "role": "Teaching Assistant"},
        )
        assert s_res.status_code == 201

        up_res = open_client.post(
            f"/api/cases/{cid}/evidence/upload",
            files=[
                (
                    "files",
                    (
                        "lab_note.txt",
                        b"2026-10-14T20:18:14Z Rohan Kulkarni entered Lab B-204 with card MNT-04.",
                        "text/plain",
                    ),
                )
            ],
        )
        assert up_res.status_code == 201
        assert up_res.json()["uploaded"][0]["processing_status"] == "COMPLETED"

        conn_res = open_client.get(f"/api/cases/{cid}/connections")
        assert conn_res.status_code == 200
        nodes = conn_res.json()
        assert any(n["tier"] == "actor" and n["title"] == "Rohan Kulkarni" for n in nodes)
        assert any(n["tier"] == "document" and n["title"] == "lab_note.txt" for n in nodes)

        find_res = open_client.get(f"/api/cases/{cid}/findings")
        assert find_res.status_code == 200
        assert len(find_res.json()) >= 1
