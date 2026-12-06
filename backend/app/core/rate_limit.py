"""Sliding-window rate limiting and HTTP security header middleware."""

from __future__ import annotations

import math
import time
from collections import deque
from threading import Lock
from typing import Deque, Dict, Optional, Tuple

from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.config import Settings


class SlidingWindowRateLimiter:
    """Thread-safe sliding-window per-client/bucket rate limiter."""

    def __init__(self, window_seconds: int = 60) -> None:
        self.window_seconds = window_seconds
        self._buckets: Dict[str, Deque[float]] = {}
        self._lock = Lock()

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()

    def allow(self, key: str, limit: int) -> Tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            dq = self._buckets.setdefault(key, deque())
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                retry_after = max(1, math.ceil(self.window_seconds - (now - dq[0])))
                return False, retry_after
            dq.append(now)
            return True, 0


rate_limiter = SlidingWindowRateLimiter(window_seconds=60)


def _classify_route_bucket(path: str, settings: Settings) -> Optional[Tuple[str, int]]:
    if path.startswith(f"{settings.api_prefix}/auth"):
        return "auth", settings.auth_rate_limit_per_minute
    if "/evidence/upload" in path:
        return "upload", settings.upload_rate_limit_per_minute
    if any(
        seg in path
        for seg in (
            "/investigations/run",
            "/investigations/reinvestigate",
            "/retrieval/",
            "/contradictions/detect",
            "/suspects/evaluate",
            "/reports/synthesize",
        )
    ):
        return "ai_ops", settings.ai_rate_limit_per_minute
    return None


class SecurityAndRateLimitMiddleware(BaseHTTPMiddleware):
    """Apply baseline security headers and route-scoped sliding-window rate limits."""

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        super().__init__(app)
        self.settings = settings

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if self.settings.rate_limit_enabled and request.method != "OPTIONS":
            classified = _classify_route_bucket(path, self.settings)
            if classified is not None:
                bucket, limit = classified
                client_ip = (request.client.host if request.client else None) or "unknown"
                allowed, retry_after = rate_limiter.allow(f"{bucket}:{client_ip}", limit)
                if not allowed:
                    return JSONResponse(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        headers={"Retry-After": str(retry_after)},
                        content={
                            "error": {
                                "code": "RATE_LIMIT_EXCEEDED",
                                "message": f"Too many requests for '{bucket}' endpoints. Retry in {retry_after}s.",
                            }
                        },
                    )

        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if path.startswith(f"{self.settings.api_prefix}/auth"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response
