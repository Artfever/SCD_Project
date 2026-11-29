"""Settings from environment variables."""

import logging
import secrets
from collections.abc import Mapping
from dataclasses import dataclass

log = logging.getLogger("gateway")

SERVICES = ("profile", "orchestrator", "analyst", "critic", "agentops")
MIN_SECRET_LENGTH = 32


def default_urls() -> dict[str, str]:
    return {name: f"http://{name}:8000" for name in SERVICES}


@dataclass(frozen=True)
class Settings:
    auth_secret: bytes
    urls: Mapping[str, str]
    token_ttl: int = 86_400
    # Requests per minute: per address for /auth, per user for starting work and for everything
    auth_limit: int = 10
    run_limit: int = 10
    api_limit: int = 240
    max_body_bytes: int = 32_768
    cors_origins: tuple[str, ...] = ()
    redis_url: str | None = None
    timeout: float = 30.0
    # Challenge, what-if and drift wait for models
    long_timeout: float = 300.0


def load_settings(env: Mapping[str, str]) -> Settings:
    secret = env.get("AUTH_SECRET", "")
    if not secret:
        log.warning("AUTH_SECRET is not set: tokens stop working when this process restarts")
        secret = secrets.token_urlsafe(48)
    elif len(secret) < MIN_SECRET_LENGTH:
        raise ValueError(f"AUTH_SECRET needs at least {MIN_SECRET_LENGTH} characters")
    return Settings(
        auth_secret=secret.encode(),
        urls={
            name: (env.get(f"{name.upper()}_URL") or url).rstrip("/")
            for name, url in default_urls().items()
        },
        token_ttl=int(env.get("AUTH_TOKEN_TTL_SECONDS") or 86_400),
        auth_limit=int(env.get("AUTH_RATE_LIMIT") or 10),
        run_limit=int(env.get("RUN_RATE_LIMIT") or 10),
        api_limit=int(env.get("API_RATE_LIMIT") or 240),
        max_body_bytes=int(env.get("MAX_BODY_BYTES") or 32_768),
        cors_origins=tuple(
            origin.strip() for origin in env.get("CORS_ORIGINS", "").split(",") if origin.strip()
        ),
        redis_url=env.get("REDIS_URL") or None,
        timeout=float(env.get("UPSTREAM_TIMEOUT_SECONDS") or 30),
        long_timeout=float(env.get("UPSTREAM_LONG_TIMEOUT_SECONDS") or 300),
    )
