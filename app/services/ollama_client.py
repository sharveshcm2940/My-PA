"""Async HTTP client for a local Ollama instance."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.exceptions import OllamaUnavailableError


class OllamaClient:
    """Thin async wrapper around Ollama's local REST API."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        embed_model: str,
        timeout_seconds: float = 120.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.embed_model = embed_model
        self.timeout_seconds = timeout_seconds

    async def check_health(self) -> dict[str, Any]:
        """Check whether the local Ollama server is reachable and list installed models."""
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                data = resp.json()
                models = [m.get("name", "") for m in data.get("models", [])]
                return {
                    "reachable": True,
                    "base_url": self.base_url,
                    "configured_model": self.model,
                    "configured_embed_model": self.embed_model,
                    "available_models": models,
                }
        except (httpx.HTTPError, ValueError) as exc:
            return {
                "reachable": False,
                "base_url": self.base_url,
                "configured_model": self.model,
                "configured_embed_model": self.embed_model,
                "error": str(exc),
            }

    async def embed(self, text: str) -> list[float]:
        """Request a vector embedding from Ollama (/api/embed with /api/embeddings fallback)."""
        try:
            async with httpx.AsyncClient(timeout=min(self.timeout_seconds, 30.0)) as client:
                resp = await client.post(
                    f"{self.base_url}/api/embed",
                    json={"model": self.embed_model, "input": text},
                )
                if resp.status_code == 404:
                    legacy = await client.post(
                        f"{self.base_url}/api/embeddings",
                        json={"model": self.embed_model, "prompt": text},
                    )
                    legacy.raise_for_status()
                    vec = legacy.json().get("embedding")
                    if not isinstance(vec, list) or not vec:
                        raise OllamaUnavailableError("Ollama returned an empty embedding.")
                    return [float(x) for x in vec]

                resp.raise_for_status()
                payload = resp.json()
                embeddings = payload.get("embeddings")
                if isinstance(embeddings, list) and embeddings and isinstance(embeddings[0], list):
                    return [float(x) for x in embeddings[0]]
                single = payload.get("embedding")
                if isinstance(single, list) and single:
                    return [float(x) for x in single]
                raise OllamaUnavailableError("Ollama embed response missing embedding vector.")
        except httpx.HTTPError as exc:
            raise OllamaUnavailableError(
                f"Failed to get embeddings from Ollama at {self.base_url}: {exc}"
            ) from exc

    async def chat_once(self, messages: list[dict[str, str]]) -> str:
        """Send a non-streaming chat request to Ollama and return the full reply text."""
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(
                    f"{self.base_url}/api/chat",
                    json={"model": self.model, "messages": messages, "stream": False},
                )
                resp.raise_for_status()
                data = resp.json()
                content = data.get("message", {}).get("content")
                if not isinstance(content, str):
                    raise OllamaUnavailableError("Unexpected response format from Ollama /api/chat.")
                return content
        except httpx.HTTPError as exc:
            raise OllamaUnavailableError(
                f"Failed to chat with Ollama model '{self.model}' at {self.base_url}: {exc}"
            ) from exc

    async def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        """Stream assistant response tokens from Ollama /api/chat."""
        client = httpx.AsyncClient(timeout=self.timeout_seconds)
        try:
            stream_ctx = client.stream(
                "POST",
                f"{self.base_url}/api/chat",
                json={"model": self.model, "messages": messages, "stream": True},
            )
            response = await stream_ctx.__aenter__()
        except httpx.HTTPError as exc:
            await client.aclose()
            raise OllamaUnavailableError(
                f"Could not connect to Ollama at {self.base_url} (model '{self.model}'): {exc}"
            ) from exc

        if response.status_code >= 400:
            body = (await response.aread()).decode("utf-8", errors="replace")
            await stream_ctx.__aexit__(None, None, None)
            await client.aclose()
            raise OllamaUnavailableError(
                f"Ollama returned HTTP {response.status_code} for model '{self.model}': {body}"
            )

        async def _token_generator() -> AsyncIterator[str]:
            try:
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if "error" in chunk:
                        raise OllamaUnavailableError(f"Ollama error: {chunk['error']}")
                    token = chunk.get("message", {}).get("content", "")
                    if token:
                        yield token
                    if chunk.get("done"):
                        break
            finally:
                await stream_ctx.__aexit__(None, None, None)
                await client.aclose()

        return _token_generator()
