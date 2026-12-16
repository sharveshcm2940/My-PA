"""Chat router with Server-Sent Events streaming, rate limiting, and per-user history."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.config import Settings, get_settings
from app.db import get_db
from app.routers.auth import get_optional_current_user
from app.schemas.chat import ChatMessageRead, ChatRequest, ChatSessionRead, ChatStatusRead
from app.services import chat_service
from app.services.auth_service import chat_rate_limiter
from app.services.ollama_client import OllamaClient, get_recent_llm_metrics

router = APIRouter(tags=["chat"])


def get_ollama_client(settings: Settings = Depends(get_settings)) -> OllamaClient:
    return OllamaClient.from_settings(settings)


@router.get("/chat/status", response_model=ChatStatusRead)
async def get_chat_status(
    ollama: OllamaClient = Depends(get_ollama_client),
) -> ChatStatusRead:
    health = await ollama.check_health()
    return ChatStatusRead(**health)


@router.get("/chat/metrics")
def get_chat_metrics(limit: int = Query(default=20, ge=1, le=100)) -> dict[str, object]:
    return {"metrics": get_recent_llm_metrics(limit=limit)}


@router.get("/chat/sessions", response_model=list[ChatSessionRead])
def get_chat_sessions(
    limit: int = Query(default=12, ge=1, le=50),
    db: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row | None = Depends(get_optional_current_user),
) -> list[ChatSessionRead]:
    user_id = int(user["id"]) if user is not None else None
    return chat_service.list_chat_sessions(db, limit=limit, user_id=user_id)


@router.post("/chat")
async def stream_chat(
    request: Request,
    payload: ChatRequest,
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
    ollama: OllamaClient = Depends(get_ollama_client),
    user: sqlite3.Row | None = Depends(get_optional_current_user),
) -> StreamingResponse:
    user_id = int(user["id"]) if user is not None else None
    client_ip = request.client.host if request.client else "unknown"
    rate_key = f"chat:u{user_id}" if user_id is not None else f"chat:ip:{client_ip}"
    chat_rate_limiter.check_and_record(
        rate_key,
        max_attempts=settings.chat_rate_limit_max,
        window_seconds=settings.chat_rate_limit_window_seconds,
        action_label="chat requests",
    )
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
    user: sqlite3.Row | None = Depends(get_optional_current_user),
) -> list[ChatMessageRead]:
    user_id = int(user["id"]) if user is not None else None
    return chat_service.get_chat_history(db, session_id, limit=limit, user_id=user_id)
