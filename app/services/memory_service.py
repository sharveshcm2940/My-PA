"""Memory storage, embedding generation, and semantic retrieval."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from typing import Sequence

import numpy as np

from app.exceptions import NotFoundError, OllamaUnavailableError
from app.schemas.memory import MemoryCreate, MemoryRead, MemorySearchResult
from app.services.ollama_client import OllamaClient

_TOKEN_RE = re.compile(r"[a-z0-9_]+")
LOCAL_EMBED_DIM = 256


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def local_hash_embedding(text: str, dim: int = LOCAL_EMBED_DIM) -> list[float]:
    """Deterministic offline hashed-ngram embedding fallback (process-independent)."""
    vec = np.zeros(dim, dtype=np.float32)
    normalized = text.lower().strip()
    if not normalized:
        return vec.tolist()

    tokens = _TOKEN_RE.findall(normalized)
    features: list[str] = list(tokens)
    for token in tokens:
        if len(token) >= 3:
            for idx in range(len(token) - 2):
                features.append(f"g:{token[idx : idx + 3]}")

    if not features:
        features = [normalized]

    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        raw = int.from_bytes(digest, "little")
        bucket = raw % dim
        sign = 1.0 if ((raw >> 63) & 1) == 0 else -1.0
        vec[bucket] += sign

    norm = float(np.linalg.norm(vec))
    if norm > 0.0:
        vec /= norm
    return [round(float(x), 6) for x in vec]


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    a = np.asarray(vec_a, dtype=np.float32)
    b = np.asarray(vec_b, dtype=np.float32)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return 0.0
    return float(np.dot(a, b) / denom)


async def embed_text(text: str, ollama_client: OllamaClient | None) -> tuple[list[float], str]:
    """Generate an embedding via Ollama when available, falling back to local hash embeddings."""
    if ollama_client is not None:
        try:
            vec = await ollama_client.embed(text)
            return vec, "ollama"
        except OllamaUnavailableError:
            pass
    return local_hash_embedding(text), "local_hash"


def _row_to_memory(row: sqlite3.Row) -> MemoryRead:
    return MemoryRead(
        id=row["id"],
        kind=row["kind"],
        title=row["title"],
        content=row["content"],
        tags=row["tags"],
        embedding_source=row["embedding_source"],
        embedding_dim=row["embedding_dim"],
        created_at=row["created_at"],
    )


async def create_memory(
    conn: sqlite3.Connection,
    payload: MemoryCreate,
    ollama_client: OllamaClient | None,
) -> MemoryRead:
    text_for_embedding = "\n".join(
        part for part in (payload.title.strip(), payload.tags.strip(), payload.content.strip()) if part
    )
    vec, source = await embed_text(text_for_embedding, ollama_client)
    now = _utc_now_iso()

    cursor = conn.execute(
        """
        INSERT INTO memories (kind, title, content, tags, embedding_json, embedding_source, embedding_dim, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            payload.kind,
            payload.title.strip(),
            payload.content.strip(),
            payload.tags.strip(),
            json.dumps(vec),
            source,
            len(vec),
            now,
        ),
    )
    row = conn.execute("SELECT * FROM memories WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return _row_to_memory(row)


def list_memories(conn: sqlite3.Connection, *, kind: str | None = None, limit: int = 50) -> list[MemoryRead]:
    if kind is not None:
        rows = conn.execute(
            "SELECT * FROM memories WHERE kind = ? ORDER BY id DESC LIMIT ?",
            (kind, limit),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM memories ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [_row_to_memory(r) for r in rows]


def delete_memory(conn: sqlite3.Connection, memory_id: int) -> None:
    cursor = conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
    if cursor.rowcount == 0:
        raise NotFoundError(f"Memory {memory_id} not found.")


async def search_memories(
    conn: sqlite3.Connection,
    query: str,
    ollama_client: OllamaClient | None,
    *,
    top_k: int = 5,
) -> list[MemorySearchResult]:
    """Retrieve the top-k most semantically relevant memories for query."""
    rows = conn.execute("SELECT * FROM memories ORDER BY id DESC").fetchall()
    if not rows:
        return []

    query_vec, query_source = await embed_text(query, ollama_client)
    local_query_vec: list[float] | None = None

    scored: list[MemorySearchResult] = []
    for row in rows:
        stored_vec = json.loads(row["embedding_json"])
        if row["embedding_source"] == query_source and len(stored_vec) == len(query_vec):
            score = cosine_similarity(query_vec, stored_vec)
        else:
            if local_query_vec is None:
                local_query_vec = local_hash_embedding(query)
            text_for_local = "\n".join(
                part for part in (row["title"], row["tags"], row["content"]) if part
            )
            score = cosine_similarity(local_query_vec, local_hash_embedding(text_for_local))

        scored.append(
            MemorySearchResult(
                id=row["id"],
                kind=row["kind"],
                title=row["title"],
                content=row["content"],
                tags=row["tags"],
                embedding_source=row["embedding_source"],
                embedding_dim=row["embedding_dim"],
                created_at=row["created_at"],
                score=round(score, 4),
            )
        )

    scored.sort(key=lambda item: item.score, reverse=True)
    return scored[:top_k]


async def summarize_and_store_session(
    conn: sqlite3.Connection,
    session_id: str,
    title: str,
    ollama_client: OllamaClient | None,
) -> MemoryRead:
    """Summarize a chat session via Ollama (or deterministic fallback) and store in memories."""
    rows = conn.execute(
        "SELECT role, content FROM chat_messages WHERE session_id = ? ORDER BY id ASC",
        (session_id,),
    ).fetchall()
    if not rows:
        raise NotFoundError(f"No chat messages found for session '{session_id}'.")

    transcript = "\n".join(f"{r['role'].upper()}: {r['content']}" for r in rows[-20:])
    summary_text: str | None = None
    if ollama_client is not None:
        try:
            summary_text = await ollama_client.chat_once(
                [
                    {
                        "role": "system",
                        "content": (
                            "Summarize this study mentoring conversation in 3-5 concise bullet points "
                            "capturing key facts, gaps identified, commitments made, and next steps."
                        ),
                    },
                    {"role": "user", "content": transcript},
                ]
            )
        except OllamaUnavailableError:
            summary_text = None

    if not summary_text:
        user_lines = [r["content"].strip() for r in rows if r["role"] == "user"][-5:]
        summary_text = "Session topics discussed: " + " | ".join(line[:140] for line in user_lines)

    effective_title = title.strip() or f"Session summary ({session_id})"
    return await create_memory(
        conn,
        MemoryCreate(
            kind="conversation_summary",
            title=effective_title,
            content=summary_text,
            tags=f"session:{session_id}",
        ),
        ollama_client,
    )
