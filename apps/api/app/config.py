"""Application configuration loaded from environment or local .env fallback."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import dotenv_values

API_ROOT = Path(__file__).resolve().parents[1]


def _read_env_map() -> dict[str, str]:
    file_vals = dotenv_values(API_ROOT / ".env", interpolate=False)
    merged: dict[str, str] = {}
    for k, v in file_vals.items():
        if v is not None:
            merged[k] = v
    for k, v in os.environ.items():
        merged[k] = v
    return merged


def _parse_bool(raw: str | None, *, default: bool) -> bool:
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes"}


def parse_allowed_origins(raw: str) -> tuple[str, ...]:
    origins: list[str] = []
    for part in raw.split(","):
        origin = part.strip().rstrip("/")
        if not origin:
            continue
        if origin == "*":
            raise ValueError("Wildcard CORS origin '*' is not permitted.")
        origins.append(origin)
    return tuple(origins)


@dataclass(frozen=True)
class Settings:
    """Validated runtime settings for FastAPI (excludes migration and admin secrets)."""

    web_origin: str
    supabase_url: str
    supabase_jwt_audience: str
    database_url: str
    supabase_secret_key: str = ""
    evidence_bucket: str = "evidence"
    gemini_api_key: str = ""
    gemini_free_project_confirmed: bool = False
    gemini_model: str = "gemini-3.5-flash-lite"
    ai_enabled: bool = False
    ai_timeout_seconds: float = 15.0
    ai_rpm_limit: int = 12
    ai_daily_limit: int = 50
    demo_mode: bool = True
    jwks_cache_ttl_seconds: int = 300

    @property
    def allowed_origins(self) -> list[str]:
        return list(parse_allowed_origins(self.web_origin))

    @property
    def expected_issuer(self) -> str:
        base = self.supabase_url.strip().rstrip("/")
        return f"{base}/auth/v1" if base else ""

    @property
    def jwks_url(self) -> str:
        base = self.supabase_url.strip().rstrip("/")
        return f"{base}/auth/v1/.well-known/jwks.json" if base else ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    env = _read_env_map()
    return Settings(
        web_origin=(env.get("WEB_ORIGIN") or "http://localhost:3000").strip(),
        supabase_url=(env.get("SUPABASE_URL") or "").strip().rstrip("/"),
        supabase_jwt_audience=(
            env.get("SUPABASE_JWT_AUDIENCE") or "authenticated"
        ).strip(),
        database_url=(env.get("DATABASE_URL") or "").strip(),
        supabase_secret_key=(env.get("SUPABASE_SECRET_KEY") or "").strip(),
        evidence_bucket=(env.get("EVIDENCE_BUCKET") or "evidence").strip()
        or "evidence",
        gemini_api_key=(env.get("GEMINI_API_KEY") or "").strip(),
        gemini_free_project_confirmed=_parse_bool(
            env.get("GEMINI_FREE_PROJECT_CONFIRMED"), default=False
        ),
        gemini_model=(env.get("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()
        or "gemini-3.5-flash-lite",
        ai_enabled=_parse_bool(env.get("AI_ENABLED"), default=False),
        ai_timeout_seconds=float((env.get("AI_TIMEOUT_SECONDS") or "15").strip()),
        ai_rpm_limit=int((env.get("AI_RPM_LIMIT") or "12").strip()),
        ai_daily_limit=int((env.get("AI_DAILY_LIMIT") or "50").strip()),
        demo_mode=_parse_bool(env.get("DEMO_MODE"), default=True),
    )


def get_migration_database_url() -> str:
    env = _read_env_map()
    return (env.get("MIGRATION_DATABASE_URL") or "").strip()
