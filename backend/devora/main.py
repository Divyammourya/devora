"""FastAPI application entrypoint.

Run locally with: ``uvicorn devora.main:app --reload``
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from devora import __version__
from devora.api import routes_projects, routes_tasks, ws
from devora.api.container import Container
from devora.config import Settings, get_settings
from devora.db.base import init_db
from devora.logging_config import configure_logging
from devora.schemas.common import HealthResponse
from devora.security.origins import UI_ORIGINS, origin_allowed

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, container: Container | None = None) -> FastAPI:
    """Application factory (tests pass their own settings/container)."""
    settings = settings or get_settings()
    configure_logging()
    init_db(settings.database_url)

    app = FastAPI(title=settings.app_name, version=__version__)
    app.state.container = container or Container(settings)

    @app.middleware("http")
    async def block_foreign_origins(request: Request, call_next):
        # Stops a web page you happen to visit from starting or approving runs.
        if request.method not in {"GET", "HEAD", "OPTIONS"} and not origin_allowed(
            request.headers.get("origin")
        ):
            return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
        return await call_next(request)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(UI_ORIGINS),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(routes_projects.router)
    app.include_router(routes_tasks.router)
    app.include_router(ws.router)

    @app.get("/api/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        return HealthResponse(
            app=settings.app_name,
            version=__version__,
            environment=settings.environment,
        )

    logger.info("%s %s started (%s)", settings.app_name, __version__, settings.environment)
    return app


app = create_app()
