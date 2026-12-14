"""Memory router: per-user notes, conversation summaries, and embedding search."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Query, Response, status

from app.config import Settings, get_settings
from app.db import get_db
from app.routers.auth import get_optional_current_user
from app.schemas.memory import (
    MemoryCreate,
    MemoryKind,
    MemoryRead,
    MemorySearchResult,
    SummarizeSessionRequest,
)
from app.services import memory_service
from app.services.ollama_client import OllamaClient

router = APIRouter(prefix="/memory", tags=["memory"])


def _get_ollama_client(settings: Settings = Depends(get_settings)) -> OllamaClient:
    return OllamaClient.from_settings(settings)


@router.post("", response_model=MemoryRead, status_code=status.HTTP_201_CREATED)
async def create_memory(
    payload: MemoryCreate,
    db: sqlite3.Connection = Depends(get_db),
    ollama: OllamaClient = Depends(_get_ollama_client),
    user: sqlite3.Row | None = Depends(get_optional_current_user),
) -> MemoryRead:
    user_id = int(user["id"]) if user is not None else None
    return await memory_service.create_memory(db, payload, ollama, user_id=user_id)


@router.get("", response_model=list[MemoryRead])
def list_memories(
    kind: MemoryKind | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row | None = Depends(get_optional_current_user),
) -> list[MemoryRead]:
    user_id = int(user["id"]) if user is not None else None
    return memory_service.list_memories(db, kind=kind, limit=limit, user_id=user_id)


@router.get("/search", response_model=list[MemorySearchResult])
async def search_memories(
    q: str = Query(..., min_length=1, max_length=500),
    top_k: int = Query(default=5, ge=1, le=25),
    db: sqlite3.Connection = Depends(get_db),
    ollama: OllamaClient = Depends(_get_ollama_client),
    user: sqlite3.Row | None = Depends(get_optional_current_user),
) -> list[MemorySearchResult]:
    user_id = int(user["id"]) if user is not None else None
    return await memory_service.search_memories(db, q, ollama, top_k=top_k, user_id=user_id)


@router.post("/summarize-session", response_model=MemoryRead, status_code=status.HTTP_201_CREATED)
async def summarize_session(
    payload: SummarizeSessionRequest,
    db: sqlite3.Connection = Depends(get_db),
    ollama: OllamaClient = Depends(_get_ollama_client),
    user: sqlite3.Row | None = Depends(get_optional_current_user),
) -> MemoryRead:
    user_id = int(user["id"]) if user is not None else None
    return await memory_service.summarize_and_store_session(
        db, payload.session_id, payload.title, ollama, user_id=user_id
    )


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(
    memory_id: int,
    db: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row | None = Depends(get_optional_current_user),
) -> Response:
    user_id = int(user["id"]) if user is not None else None
    memory_service.delete_memory(db, memory_id, user_id=user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
