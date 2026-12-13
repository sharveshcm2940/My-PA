"""Chat router with Server-Sent Events streaming via local Ollama."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from app.config import Settings, get_settings
from app.db import get_db
from app.routers.auth import get_optional_current_user
from app.schemas.chat import ChatMessageRead, ChatRequest, ChatSessionRead, ChatStatusRead
from app.services import chat_service
from app.services.ollama_client import OllamaClient

router = APIRouter(tags=["chat"])


def get_ollama_client(settings: Settings = Depends(get_settings)) -> OllamaClient:
    return OllamaClient(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        embed_model=settings.ollama_embed_model,
        timeout_seconds=settings.ollama_timeout_seconds,
    )


@router.get("/chat/status", response_model=ChatStatusRead)
async def get_chat_status(
    ollama: OllamaClient = Depends(get_ollama_client),
) -> ChatStatusRead:
    health = await ollama.check_health()
    return ChatStatusRead(**health)


@router.get("/chat/sessions", response_model=list[ChatSessionRead])
def get_chat_sessions(
    limit: int = Query(default=12, ge=1, le=50),
    db: sqlite3.Connection = Depends(get_db),
) -> list[ChatSessionRead]:
    return chat_service.list_chat_sessions(db, limit=limit)


@router.post("/chat")
async def stream_chat(
    payload: ChatRequest,
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
    ollama: OllamaClient = Depends(get_ollama_client),
    user: sqlite3.Row | None = Depends(get_optional_current_user),
) -> StreamingResponse:
    user_id = int(user["id"]) if user is not None else None
    event_stream = await chat_service.prepare_and_stream_chat(
        db, payload, settings, ollama, user_id=user_id
    )
    return StreamingResponse(
        event_stream,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/chat/history/{session_id}", response_model=list[ChatMessageRead])
def get_chat_history(
    session_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    db: sqlite3.Connection = Depends(get_db),
) -> list[ChatMessageRead]:
    return chat_service.get_chat_history(db, session_id, limit=limit)
