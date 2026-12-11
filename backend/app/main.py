from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import router
from .auth_routes import auth_router
from .command_routes import command_router
from .config import settings
from .db import Base, SessionLocal, engine
from .ops_routes import ops_router
from .seed import seed_bootstrap_admins, seed_demo, seed_demo_operational
from .team_routes import team_router

_hits: dict[str, deque[float]] = defaultdict(deque)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if not settings.demo and settings.secret_key == "dev-only-change-me":
        raise RuntimeError("Refusing to start in non-demo mode with default SECRET_KEY (FR-AUTH-030)")
    Base.metadata.create_all(engine)
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    if settings.demo:
        with SessionLocal() as db:
            seed_demo(db)
    else:
        with SessionLocal() as db:
            seed_demo_operational(db)
    with SessionLocal() as db:
        seed_bootstrap_admins(db)
    yield


app = FastAPI(title="CrisisSense API", version="1.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_origin_regex=settings.allowed_origin_regex,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Idempotency-Key", "X-Receipt-Token"],
)
app.include_router(router)
app.include_router(auth_router)
app.include_router(ops_router)
app.include_router(command_router)
app.include_router(team_router)


@app.middleware("http")
async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Rate limiting (emergency intake gets a far higher ceiling) and security headers."""
    path = request.url.path
    if path.startswith("/api/") and path != "/api/v1/health":
        if path == "/api/v1/reports" and request.method == "POST":
            limit, bucket = settings.report_rate_limit_per_min, "reports"
        elif path == "/api/v1/auth/login":
            limit, bucket = settings.login_rate_limit_per_min, "login"
        else:
            limit, bucket = settings.rate_limit_per_min * 5, "api"
        key = f"{bucket}:{request.client.host if request.client else 'unknown'}"
        q = _hits[key]
        now = time.monotonic()
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= limit:
            return JSONResponse({"detail": "Too many requests. Please wait a moment and retry."}, 429, headers={"Retry-After": "30"})
        q.append(now)
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Permissions-Policy"] = "microphone=(self), geolocation=(self), camera=()"
    resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    resp.headers["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "img-src 'self' data: blob: https://*.googleusercontent.com https://*.basemaps.cartocdn.com https://*.tile.openstreetmap.org https://server.arcgisonline.com https://api.maptiler.com; "
        "media-src 'self' blob: https://d8j0ntlcm91z4.cloudfront.net; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://db.onlinewebfonts.com; "
        "font-src 'self' https://fonts.gstatic.com https://db.onlinewebfonts.com data:; "
        "script-src 'self' https://apis.google.com; "
        "connect-src 'self' https://identitytoolkit.googleapis.com https://securetoken.googleapis.com https://www.googleapis.com https://nominatim.openstreetmap.org; "
        "frame-src 'self' https://*.firebaseapp.com; "
        "frame-ancestors 'none'"
    )
    return resp


if settings.web_dir.exists():
    assets_dir = settings.web_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise HTTPException(404, "Not found")
        candidate = (settings.web_dir / full_path).resolve()
        if full_path and candidate.is_file() and settings.web_dir.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(settings.web_dir / "index.html")
