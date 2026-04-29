from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Deque

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.routes.analyze import router as analyze_router
from app.routes.health import router as health_router
from app.routes.history import router as history_router
from app.routes.jobs import router as jobs_router


class InMemoryRateLimiter:
    def __init__(self, window_ms: int, max_requests: int) -> None:
        self.window_seconds = window_ms / 1000.0
        self.max_requests = max_requests
        self.requests: dict[str, Deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        bucket = self.requests[key]

        while bucket and now - bucket[0] > self.window_seconds:
            bucket.popleft()

        if len(bucket) >= self.max_requests:
            return False

        bucket.append(now)
        return True


limiter = InMemoryRateLimiter(settings.rate_limit_window_ms, settings.rate_limit_max)
app = FastAPI(title="SpamShield API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.client_origin],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
    return response


@app.middleware("http")
async def analyze_rate_limit(request: Request, call_next):
    if request.url.path == "/api/analyze" and request.method.upper() == "POST":
        client_host = request.client.host if request.client else "unknown"
        if not limiter.allow(client_host):
            return JSONResponse(
                status_code=429,
                content={"message": "Too many analysis requests, please try again later."},
            )

    return await call_next(request)


@app.get("/")
async def root() -> dict[str, object]:
    return {
        "name": "SpamShield API",
        "status": "running",
        "docs": {
            "health": "/api/health",
            "analyze": "/api/analyze",
            "history": "/api/history",
        },
    }


app.include_router(health_router, prefix="/api/health", tags=["health"])
app.include_router(analyze_router, prefix="/api/analyze", tags=["analyze"])
app.include_router(history_router, prefix="/api/history", tags=["history"])
app.include_router(jobs_router, prefix="/api/jobs", tags=["jobs"])


@app.exception_handler(404)
async def not_found_handler(request: Request, _exc: Exception):
    return JSONResponse(
        status_code=404,
        content={
            "error": "Not Found",
            "message": f"No route found for {request.method} {request.url.path}",
        },
    )


@app.exception_handler(Exception)
async def internal_error_handler(_request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"error": "Internal Server Error", "message": str(exc) or "Internal server error"},
    )
