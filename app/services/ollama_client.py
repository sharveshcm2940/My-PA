"""Async HTTP client for a local Ollama instance with tuning, error clarity, and JSON repair."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Callable
from typing import TYPE_CHECKING, Any

import httpx

from app.exceptions import OllamaUnavailableError

if TYPE_CHECKING:
    from app.config import Settings


def extract_json_object(raw: str) -> dict[str, Any] | None:
    """Extract the first valid JSON object from raw model text (handling code fences)."""
    text = raw.strip()
    if text.startswith("```"):
        lines = [ln for ln in text.splitlines() if not ln.strip().startswith("```")]
        text = "\n".join(lines).strip()
    try:
        direct = json.loads(text)
        if isinstance(direct, dict):
            return direct
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        parsed = json.loads(text[start : end + 1])
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


class OllamaClient:
    """Thin async wrapper around Ollama's local REST API."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        embed_model: str,
        timeout_seconds: float = 120.0,
        keep_alive: str = "15m",
        num_ctx: int = 4096,
        temperature: float = 0.2,
        top_p: float = 0.85,
        num_predict: int = 900,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.embed_model = embed_model
        self.timeout_seconds = timeout_seconds
        self.keep_alive = keep_alive
        self.num_ctx = num_ctx
        self.temperature = temperature
        self.top_p = top_p
        self.num_predict = num_predict

    @classmethod
    def from_settings(cls, settings: Settings) -> OllamaClient:
        return cls(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            embed_model=settings.ollama_embed_model,
            timeout_seconds=settings.ollama_timeout_seconds,
            keep_alive=settings.ollama_keep_alive,
            num_ctx=settings.ollama_num_ctx,
            temperature=settings.ollama_temperature,
            top_p=settings.ollama_top_p,
            num_predict=settings.ollama_num_predict,
        )

    def _chat_options(self, *, temperature: float | None = None, num_predict: int | None = None) -> dict[str, Any]:
        return {
            "temperature": self.temperature if temperature is None else temperature,
            "top_p": self.top_p,
            "num_ctx": self.num_ctx,
            "num_predict": self.num_predict if num_predict is None else num_predict,
        }

    def _format_http_error(self, status_code: int, body: str) -> str:
        lower = body.lower()
        if status_code == 404 or "not found" in lower:
            return (
                f"Configured Ollama model '{self.model}' was not found on {self.base_url}. "
                f"Pull it with 'ollama pull {self.model}' or update OLLAMA_MODEL in .env."
            )
        return f"Ollama returned HTTP {status_code} for model '{self.model}': {body[:240]}"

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
                    json={"model": self.embed_model, "input": text, "keep_alive": self.keep_alive},
                )
                if resp.status_code == 404:
                    legacy = await client.post(
                        f"{self.base_url}/api/embeddings",
                        json={"model": self.embed_model, "prompt": text, "keep_alive": self.keep_alive},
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
        except httpx.TimeoutException as exc:
            raise OllamaUnavailableError(
                f"Ollama embedding timed out after {min(self.timeout_seconds, 30.0):.0f}s."
            ) from exc
        except httpx.HTTPError as exc:
            raise OllamaUnavailableError(
                f"Failed to get embeddings from Ollama at {self.base_url}: {exc}"
            ) from exc

    async def chat_once(
        self,
        messages: list[dict[str, str]],
        *,
        format_json: bool = False,
        temperature: float | None = None,
        num_predict: int | None = None,
    ) -> str:
        """Send a non-streaming chat request to Ollama and return the full reply text."""
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "keep_alive": self.keep_alive,
            "options": self._chat_options(temperature=temperature, num_predict=num_predict),
        }
        if format_json:
            payload["format"] = "json"
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(f"{self.base_url}/api/chat", json=payload)
                if resp.status_code >= 400:
                    raise OllamaUnavailableError(self._format_http_error(resp.status_code, resp.text))
                data = resp.json()
                content = data.get("message", {}).get("content")
                if not isinstance(content, str):
                    raise OllamaUnavailableError("Unexpected response format from Ollama /api/chat.")
                return content
        except httpx.TimeoutException as exc:
            raise OllamaUnavailableError(
                f"Ollama timed out after {self.timeout_seconds:.0f}s for model '{self.model}'. "
                "Try a shorter prompt or a lighter model."
            ) from exc
        except httpx.HTTPError as exc:
            raise OllamaUnavailableError(
                f"Failed to chat with Ollama model '{self.model}' at {self.base_url}: {exc}"
            ) from exc

    async def chat_json_with_repair[T](
        self,
        messages: list[dict[str, str]],
        validator: Callable[[dict[str, Any]], T],
        schema_hint: str,
    ) -> T | None:
        """
        Call chat_once in JSON mode, validate with `validator`, retry once with a repair prompt
        if malformed/invalid, and return None if both attempts fail.
        """
        try:
            raw = await self.chat_once(messages, format_json=True, temperature=0.1)
        except TypeError:
            # Backward compatibility for simple test doubles overriding chat_once(messages)
            raw = await self.chat_once(messages)

        last_err = "malformed JSON"
        parsed = extract_json_object(raw)
        if parsed is not None:
            try:
                return validator(parsed)
            except (ValueError, TypeError, KeyError) as exc:
                last_err = str(exc)

        repair_messages = [
            *messages,
            {"role": "assistant", "content": raw[:1500]},
            {
                "role": "user",
                "content": (
                    f"Your previous reply failed JSON validation ({last_err}). "
                    f"Return ONLY a single valid JSON object matching this exact schema: {schema_hint}"
                ),
            },
        ]
        try:
            repaired_raw = await self.chat_once(repair_messages, format_json=True, temperature=0.0)
        except TypeError:
            repaired_raw = await self.chat_once(repair_messages)

        repaired = extract_json_object(repaired_raw)
        if repaired is None:
            return None
        try:
            return validator(repaired)
        except (ValueError, TypeError, KeyError):
            return None

    async def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        """Stream assistant response tokens from Ollama /api/chat."""
        client = httpx.AsyncClient(timeout=self.timeout_seconds)
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "keep_alive": self.keep_alive,
            "options": self._chat_options(),
        }
        try:
            stream_ctx = client.stream("POST", f"{self.base_url}/api/chat", json=payload)
            response = await stream_ctx.__aenter__()
        except httpx.TimeoutException as exc:
            await client.aclose()
            raise OllamaUnavailableError(
                f"Ollama timed out after {self.timeout_seconds:.0f}s for model '{self.model}'. "
                "Try a shorter prompt or retry."
            ) from exc
        except httpx.HTTPError as exc:
            await client.aclose()
            raise OllamaUnavailableError(
                f"Could not connect to Ollama at {self.base_url} (model '{self.model}'): {exc}"
            ) from exc

        if response.status_code >= 400:
            body = (await response.aread()).decode("utf-8", errors="replace")
            await stream_ctx.__aexit__(None, None, None)
            await client.aclose()
            raise OllamaUnavailableError(self._format_http_error(response.status_code, body))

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
            except httpx.TimeoutException as exc:
                raise OllamaUnavailableError(
                    f"Ollama stream timed out after {self.timeout_seconds:.0f}s."
                ) from exc
            finally:
                await stream_ctx.__aexit__(None, None, None)
                await client.aclose()

        return _token_generator()


async def call_json_with_repair[T](
    ollama_client: Any,
    messages: list[dict[str, str]],
    validator: Callable[[dict[str, Any]], T],
    schema_hint: str,
) -> T | None:
    """
    Invoke `ollama_client` (real OllamaClient or minimal test double) with strict JSON
    parsing, schema validation, and a single repair-prompt retry on malformed output.
    """
    if hasattr(ollama_client, "chat_json_with_repair"):
        return await ollama_client.chat_json_with_repair(messages, validator, schema_hint)

    raw = await ollama_client.chat_once(messages)
    last_err = "malformed JSON"
    parsed = extract_json_object(raw)
    if parsed is not None:
        try:
            return validator(parsed)
        except (ValueError, TypeError, KeyError) as exc:
            last_err = str(exc)

    repair_messages = [
        *messages,
        {"role": "assistant", "content": raw[:1500]},
        {
            "role": "user",
            "content": (
                f"Your previous reply failed JSON validation ({last_err}). "
                f"Return ONLY a single valid JSON object matching: {schema_hint}"
            ),
        },
    ]
    repaired_raw = await ollama_client.chat_once(repair_messages)
    repaired = extract_json_object(repaired_raw)
    if repaired is None:
        return None
    try:
        return validator(repaired)
    except (ValueError, TypeError, KeyError):
        return None
