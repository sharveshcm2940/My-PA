"""FastAPI application entry point for the Sensei personal study assistant."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.db import init_db
from app.exceptions import register_exception_handlers
from app.routers import academics, auth, chat, memory, notifications, onboarding, placement, scheduler, tasks
from app.routers import settings as settings_router
from app.services.ollama_client import OllamaClient
from app.services.scheduler_service import SchedulerRunner


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    init_db(settings.db_path)

    runner: SchedulerRunner | None = None
    warmup_task: asyncio.Task[object] | None = None
    if settings.scheduler_enabled and settings.db_path != ":memory:":
        runner = SchedulerRunner(settings)
        runner.start()
        warmup_task = asyncio.create_task(OllamaClient.from_settings(settings).warmup())
    app.state.scheduler_runner = runner

    try:
        yield
    finally:
        if warmup_task is not None and not warmup_task.done():
            warmup_task.cancel()
        if runner is not None:
            await runner.stop()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="Offline personal study assistant powered by FastAPI, SQLite, and local Ollama.",
        lifespan=lifespan,
    )
    register_exception_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            settings.frontend_url,
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:4173",
            "http://localhost:4173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router)
    app.include_router(onboarding.router)
    app.include_router(chat.router)
    app.include_router(tasks.router)
    app.include_router(academics.router)
    app.include_router(placement.router)
    app.include_router(memory.router)
    app.include_router(scheduler.router)
    app.include_router(settings_router.router)
    app.include_router(notifications.router)

    frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
    if frontend_dir.exists():
        app.mount("/static", StaticFiles(directory=str(frontend_dir)), name="static")

        @app.get("/", include_in_schema=False)
        async def serve_index() -> FileResponse:
            return FileResponse(frontend_dir / "index.html")

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, object]:
        cfg = get_settings()
        client = OllamaClient(
            base_url=cfg.ollama_base_url,
            model=cfg.ollama_model,
            embed_model=cfg.ollama_embed_model,
            timeout_seconds=cfg.ollama_timeout_seconds,
        )
        ollama_status = await client.check_health()
        return {
            "status": "ok",
            "app": cfg.app_name,
            "database": cfg.db_path,
            "scheduler_enabled": cfg.scheduler_enabled,
            "ollama": ollama_status,
        }

    return app


app = create_app()
