"""Chat request and history schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000)
    session_id: str = Field(default="default", min_length=1, max_length=100)
    include_memory: bool = True
    memory_top_k: int | None = Field(default=None, ge=1, le=15)


class ChatMessageRead(BaseModel):
    id: int
    session_id: str
    role: str
    content: str
    created_at: str
