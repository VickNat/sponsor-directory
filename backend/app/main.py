"""FastAPI application.

    uv run uvicorn app.main:app --reload

Starts the refresh scheduler on startup (daily cron + a startup refresh when data is stale).
Run a single worker process: each process would otherwise run its own scheduler.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session, sessionmaker

from app.api.routes import router
from app.config import Settings, get_settings
from app.db import SessionLocal

DESCRIPTION = (
    "Directory of companies **licensed to sponsor work visas**. "
    "This is a sponsor directory, not a job board: a listing means a company can sponsor, "
    "not that it has open roles."
)


def _configure_logging() -> None:
    app_log = logging.getLogger("app")
    if not app_log.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        app_log.addHandler(handler)
        app_log.setLevel(logging.INFO)
        app_log.propagate = False


def create_app(
    settings: Settings | None = None, session_factory: sessionmaker[Session] | None = None
) -> FastAPI:
    settings = settings or get_settings()
    factory = session_factory or SessionLocal

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        scheduler = None
        if settings.scheduler_enabled:
            from app.scheduler import build_scheduler

            scheduler = build_scheduler(settings, factory)
            scheduler.start()
        app.state.scheduler = scheduler
        try:
            yield
        finally:
            if scheduler is not None:
                scheduler.shutdown(wait=False)
            # A refresh thread still running dies with the process; record that honestly.
            from app.ingest import mark_active_run_interrupted

            mark_active_run_interrupted(factory, "interrupted: API server shut down during the run")

    _configure_logging()
    app = FastAPI(
        title="Sponsor Directory API", version="0.1.0", description=DESCRIPTION, lifespan=lifespan
    )
    app.state.settings = settings
    app.state.session_factory = factory
    app.state.scheduler = None
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


app = create_app()
