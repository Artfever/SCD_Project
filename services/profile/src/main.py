"""M2 Profile, session and cache: users, profiles, ideas, versions, runs and cached results."""

import logging
import os

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse

from src.cache import Cache, cache_from_url
from src.database import Database
from src.errors import BadCredentialsError, ConflictError, InvalidError, NotFoundError
from src.repositories import Repository
from src.routes import account_routes, cache_routes, library_routes
from src.services import Accounts, Library, ResultCache

SERVICE = "profile"
log = logging.getLogger(SERVICE)

STATUS_OF: dict[type[Exception], int] = {
    BadCredentialsError: 401,
    NotFoundError: 404,
    ConflictError: 409,
    InvalidError: 422,
}


def create_app(repository: Repository | None = None, cache: Cache | None = None) -> FastAPI:
    app = FastAPI(title=f"scd-{SERVICE}")
    store = repository or Repository(Database())
    results = ResultCache(
        cache or cache_from_url(os.environ.get("REDIS_URL")),
        default_ttl=int(os.environ.get("CACHE_TTL_SECONDS", "3600")),
    )

    def failed(_: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=STATUS_OF[type(error)])

    for kind in STATUS_OF:
        app.add_exception_handler(kind, failed)

    @app.exception_handler(RequestValidationError)
    def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        # The default answer echoes the input, which can be a password
        problems = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()]
        return JSONResponse({"detail": "; ".join(problems)}, status_code=422)

    @app.exception_handler(psycopg.OperationalError)
    def database_down(_: Request, error: psycopg.OperationalError) -> JSONResponse:
        log.error("database unavailable: %s", error)
        return JSONResponse({"detail": "database unavailable"}, status_code=503)

    @app.get("/health")
    def health() -> dict[str, str]:
        """Liveness: the process is running."""
        return {"status": "ok", "service": SERVICE}

    @app.get("/ready")
    def ready() -> dict[str, str]:
        """Readiness: the database answers and is migrated. A missing cache only costs speed."""
        store.ping()
        return {"status": "ready", "service": SERVICE}

    @app.get("/metrics", response_class=PlainTextResponse)
    def metrics() -> str:
        return "".join(
            f"profile_cache_{name}_total {results.metrics[name]}\n" for name in ("hits", "misses")
        )

    app.include_router(account_routes(Accounts(store)))
    app.include_router(library_routes(Library(store)))
    app.include_router(cache_routes(results))
    return app


app = create_app()
