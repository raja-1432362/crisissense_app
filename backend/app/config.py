"""Runtime configuration, read once from environment variables."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_env_file = ROOT / ".env"
if _env_file.is_file():
    for _line in _env_file.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())


class Settings:
    database_url: str = os.getenv("DATABASE_URL", f"sqlite:///{ROOT / 'crisissense.db'}")
    mongo_uri: str = os.getenv("MONGO_URI", "")
    mongo_db: str = os.getenv("MONGO_DB", "crisissense")
    secret_key: str = os.getenv("SECRET_KEY", "dev-only-change-me")
    demo: bool = os.getenv("CRISISSENSE_DEMO", "0") == "1"
    firebase_project_id: str = os.getenv("FIREBASE_PROJECT_ID", "")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    media_dir: Path = Path(os.getenv("MEDIA_DIR", str(ROOT / "media")))
    data_dir: Path = Path(os.getenv("DATA_DIR", str(ROOT / "data")))
    web_dir: Path = Path(os.getenv("WEB_DIR", str(ROOT / "frontend" / "dist")))
    max_media_bytes: int = int(os.getenv("MAX_MEDIA_BYTES", str(10 * 1024 * 1024)))
    rate_limit_per_min: int = int(os.getenv("RATE_LIMIT_PER_MIN", "60"))
    login_rate_limit_per_min: int = int(os.getenv("LOGIN_RATE_LIMIT_PER_MIN", "10"))
    report_rate_limit_per_min: int = int(os.getenv("REPORT_RATE_LIMIT_PER_MIN", "300"))
    stale_resource_hours: int = int(os.getenv("STALE_RESOURCE_HOURS", "24"))
    access_token_ttl_sec: int = int(os.getenv("ACCESS_TOKEN_TTL_SEC", "1800"))
    refresh_token_ttl_sec: int = int(os.getenv("REFRESH_TOKEN_TTL_SEC", "43200"))
    idle_timeout_sec: int = int(os.getenv("IDLE_TIMEOUT_SEC", "1800"))
    step_up_fresh_sec: int = int(os.getenv("STEP_UP_FRESH_SEC", "900"))
    unreviewed_critical_min: int = int(os.getenv("UNREVIEWED_CRITICAL_MIN", "5"))
    guidance_review_max_days: int = int(os.getenv("GUIDANCE_REVIEW_MAX_DAYS", "90"))
    allowed_origins: list[str] = [
        origin.strip()
        for origin in os.getenv(
            "ALLOWED_ORIGINS",
            "https://crisissense-app.vercel.app,http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080,http://127.0.0.1:8080",
        ).split(",")
        if origin.strip()
    ]
    allowed_origin_regex: str = os.getenv(
        "ALLOWED_ORIGIN_REGEX",
        r"^https://crisissense-app[a-z0-9-]*\.vercel\.app$",
    )


settings = Settings()
