"""FastAPI application.

    uv run uvicorn app.main:app --reload
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config import get_settings

DESCRIPTION = (
    "Directory of companies **licensed to sponsor work visas**. "
    "This is a sponsor directory, not a job board: a listing means a company can sponsor, "
    "not that it has open roles."
)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Sponsor Directory API", version="0.1.0", description=DESCRIPTION)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


app = create_app()
