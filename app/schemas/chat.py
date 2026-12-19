"""Chat request and history schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000)
    session_id: str = Field(default="default", min_length=1, max_length=100)
    include_memory: bool = True
    memory_top_k: int | None = Field(default=None, ge=1, le=15)
    think_harder: bool = False
    preview_brain_dump: bool = False


class ChatMessageRead(BaseModel):
    id: int
    session_id: str
    role: str
    content: str
    created_at: str


class ChatSessionRead(BaseModel):
    session_id: str
    message_count: int
    last_message: str
    updated_at: str


class ChatStatusRead(BaseModel):
    reachable: bool
    base_url: str
    configured_model: str
    configured_embed_model: str
    available_models: list[str] = Field(default_factory=list)
    error: str | None = None
