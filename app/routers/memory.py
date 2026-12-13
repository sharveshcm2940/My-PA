"""Memory router: notes, conversation summaries, and embedding search."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Query, Response, status

from app.config import Settings, get_settings
from app.db import get_db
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
    return OllamaClient(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        embed_model=settings.ollama_embed_model,
        timeout_seconds=settings.ollama_timeout_seconds,
    )


@router.post("", response_model=MemoryRead, status_code=status.HTTP_201_CREATED)
async def create_memory(
    payload: MemoryCreate,
    db: sqlite3.Connection = Depends(get_db),
    ollama: OllamaClient = Depends(_get_ollama_client),
) -> MemoryRead:
    return await memory_service.create_memory(db, payload, ollama)


@router.get("", response_model=list[MemoryRead])
def list_memories(
    kind: MemoryKind | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: sqlite3.Connection = Depends(get_db),
) -> list[MemoryRead]:
    return memory_service.list_memories(db, kind=kind, limit=limit)


@router.get("/search", response_model=list[MemorySearchResult])
async def search_memories(
    q: str = Query(..., min_length=1, max_length=500),
    top_k: int = Query(default=5, ge=1, le=25),
    db: sqlite3.Connection = Depends(get_db),
    ollama: OllamaClient = Depends(_get_ollama_client),
) -> list[MemorySearchResult]:
    return await memory_service.search_memories(db, q, ollama, top_k=top_k)


@router.post("/summarize-session", response_model=MemoryRead, status_code=status.HTTP_201_CREATED)
async def summarize_session(
    payload: SummarizeSessionRequest,
    db: sqlite3.Connection = Depends(get_db),
    ollama: OllamaClient = Depends(_get_ollama_client),
) -> MemoryRead:
    return await memory_service.summarize_and_store_session(db, payload.session_id, payload.title, ollama)


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(memory_id: int, db: sqlite3.Connection = Depends(get_db)) -> Response:
    memory_service.delete_memory(db, memory_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
