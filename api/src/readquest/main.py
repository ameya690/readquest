"""ASGI entrypoint: ``uvicorn readquest.main:app``."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from readquest import __version__
from readquest.api.routes import router
from readquest.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="ReadQuest API",
        version=__version__,
        description=(
            "Read-aloud miscue scoring, decodable story generation and phonics "
            "mastery for the ReadQuest reading tutor."
        ),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Server-Timing"],
    )
    app.include_router(router)

    @app.get("/healthz", tags=["meta"])
    async def healthz() -> dict[str, str]:
        return {
            "status": "ok",
            "asr": settings.effective_asr_provider.value,
            "llm": settings.effective_llm_provider.value,
        }

    return app


app = create_app()
