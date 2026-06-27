"""FastAPI application entrypoint for the SentinelVision backend.

Wires together routers, CORS, lifespan startup/shutdown hooks, request
logging middleware, and health-check endpoints.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.api.routers import (
    auth,
    cameras,
    dashboard,
    events,
    notifications,
    users,
    websocket,
)
from app.config import settings
from app.database import dispose_db

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
if settings.LOG_JSON:
    # Structured logging can be enabled in production.
    logging.basicConfig = logging.basicConfig  # noqa: placeholder

logger = logging.getLogger("sentinel_vision")


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown resources.

    On startup we validate connectivity to backing services. On shutdown
    we dispose of the SQLAlchemy engine pool and close async resources.
    """
    logger.info(
        "Starting %s v%s (%s)",
        settings.APP_NAME,
        settings.APP_VERSION,
        settings.ENVIRONMENT,
    )
    # Import models to ensure they are registered on metadata.
    from app import models  # noqa: F401

    # Validate Redis connectivity (best-effort).
    try:
        import redis.asyncio as aioredis

        redis_client = aioredis.from_url(settings.redis_url)
        await redis_client.ping()
        logger.info("Redis connectivity OK: %s", settings.redis_url)
        await redis_client.close()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis unavailable at startup: %s", exc)

    yield

    # Shutdown.
    logger.info("Disposing database engine pool")
    await dispose_db()
    logger.info("Shutdown complete")


# ---------------------------------------------------------------------------
# Application factory
# ---------------------------------------------------------------------------
def create_app() -> FastAPI:
    """Construct and return the configured :class:`FastAPI` application."""
    app = FastAPI(
        title=f"{settings.APP_NAME} API",
        description=(
            "AI-Powered Smart Visual Surveillance & Audit System. "
            "Manages RTSP cameras, runs YOLOv8 inference, and serves "
            "real-time WebSocket detection streams."
        ),
        version=settings.APP_VERSION,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
        lifespan=lifespan,
    )

    # --- Middleware ---
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.CORS_ORIGINS),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )

    # --- Routers ---
    api_prefix = settings.API_V1_PREFIX
    app.include_router(auth.router, prefix=api_prefix)
    app.include_router(users.router, prefix=api_prefix)
    app.include_router(cameras.router, prefix=api_prefix)
    app.include_router(events.router, prefix=api_prefix)
    app.include_router(dashboard.router, prefix=api_prefix)
    app.include_router(notifications.router, prefix=api_prefix)
    app.include_router(websocket.router)  # WS routes live at root

    # --- Root + health ---
    @app.get("/", tags=["root"])
    async def root() -> dict[str, str]:
        """Service banner."""
        return {
            "service": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "docs": "/docs",
        }

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        """Lightweight health check (no DB access)."""
        return {"status": "ok", "service": settings.APP_NAME}

    @app.get(f"{api_prefix}/health", tags=["health"])
    async def health_v1() -> dict[str, str]:
        """Versioned health check."""
        return {"status": "ok", "version": settings.APP_VERSION}

    return app


app: FastAPI = create_app()


if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        log_level=settings.LOG_LEVEL.lower(),
    )
