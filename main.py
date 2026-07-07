"""FastAPI application bootstrap and router wiring."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

from config.env_config import settings
from src.infrastructure.middlewares.custom_exception import CustomErrorHandlingMiddleware
from src.infrastructure.rate_limit import limiter, rate_limit_handler
from src.infrastructure.middlewares.http_exception import http_exception_handler
from src.infrastructure.middlewares.request_validator_exception import (
    validation_exception_handler,
)
from src.routers import auth, dashboard, health, knowledge_base, patient, report, scribe
from src.utils.logging_config import configure_logging, get_logger

configure_logging()
logger = get_logger()


def create_app() -> FastAPI:
    # API docs are exposed only in debug/non-production so schemas aren't public in prod.
    docs_enabled = settings.debug
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )

    # Rate limiting (slowapi): the limiter is read from app.state by the route decorators.
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, rate_limit_handler)

    # Cross-cutting middleware (catch-all first so it wraps everything).
    app.add_middleware(CustomErrorHandlingMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allow_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Centralized exception handlers → standard response envelope.
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)

    # Local storage static mount (TEST storage flow serves files here).
    storage_dir = Path(settings.local_storage_dir)
    storage_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/storage", StaticFiles(directory=str(storage_dir)), name="storage")

    # Routers (feature routers are added per slice).
    app.include_router(health.router, prefix=settings.api_v1_prefix)
    app.include_router(auth.router, prefix=settings.api_v1_prefix)
    app.include_router(patient.router, prefix=settings.api_v1_prefix)
    app.include_router(scribe.router, prefix=settings.api_v1_prefix)
    app.include_router(report.router, prefix=settings.api_v1_prefix)
    app.include_router(report.public_router, prefix=settings.api_v1_prefix)
    app.include_router(knowledge_base.router, prefix=settings.api_v1_prefix)
    app.include_router(dashboard.router, prefix=settings.api_v1_prefix)

    @app.get("/", tags=["root"])
    async def root() -> dict[str, str]:
        return {
            "name": settings.app_name,
            "docs": "/docs",
            "health": f"{settings.api_v1_prefix}/health",
        }

    logger.info("%s initialized (active_env=%s)", settings.app_name, settings.active_env)
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host=settings.host, port=settings.port, reload=settings.debug)
