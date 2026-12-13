"""Memory and semantic search schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

MemoryKind = Literal["note", "conversation_summary"]


class MemoryCreate(BaseModel):
    kind: MemoryKind = "note"
    title: str = Field(default="", max_length=200)
    content: str = Field(..., min_length=1, max_length=8000)
    tags: str = Field(default="", max_length=300)


class MemoryRead(BaseModel):
    id: int
    kind: MemoryKind
    title: str
    content: str
    tags: str
    embedding_source: str
    embedding_dim: int
    created_at: str


class MemorySearchResult(MemoryRead):
    score: float


class SummarizeSessionRequest(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=100)
    title: str = Field(default="", max_length=200)
