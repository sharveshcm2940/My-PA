"""Async HTTP client for local Ollama with connection pooling, dual-model feature routing, tuning, and telemetry."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import deque
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal
from weakref import WeakKeyDictionary

import httpx

from app.exceptions import OllamaUnavailableError

if TYPE_CHECKING:
    from app.config import Settings

logger = logging.getLogger("sensei.ollama")

FeatureKind = Literal["chat", "checkin", "quiz", "plan", "teach", "interview", "resume", "think_harder"]

_HTTP_CLIENTS_BY_LOOP: WeakKeyDictionary[asyncio.AbstractEventLoop, dict[str, httpx.AsyncClient]] = (
    WeakKeyDictionary()
)
_TAGS_CACHE: dict[str, tuple[float, set[str]]] = {}
_THINK_SUPPORTED_CACHE: dict[tuple[str, str], bool] = {}
_RECENT_METRICS: deque[dict[str, Any]] = deque(maxlen=100)


def record_chat_metric(entry: dict[str, Any]) -> None:
    """Record latency telemetry for one chat/LLM call and log a structured line."""
    _RECENT_METRICS.append(entry)
    logger.info(
        "chat_metric route=%s model=%s cold=%s prompt_toks=%s out_toks=%s ttft_s=%s tps=%s total_s=%s mem_ms=%s",
        entry.get("route", "llm"),
        entry.get("model", "-"),
        entry.get("cold", False),
        entry.get("prompt_tokens", 0),
        entry.get("output_tokens", 0),
        entry.get("ttft_s", 0.0),
        entry.get("tps", 0.0),
        entry.get("total_s", 0.0),
        entry.get("memory_ms", 0.0),
    )


def get_recent_llm_metrics(limit: int = 30) -> list[dict[str, Any]]:
    """Return the most recent recorded chat/LLM latency telemetry entries."""
    items = list(_RECENT_METRICS)
    return items[-limit:]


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


@dataclass(slots=True)
class FeatureTuning:
    """Resolved model, prediction cap, and thinking setting for a feature call."""

    model: str
    num_predict: int
    think: bool
    feature: str
    feature_caps: dict[str, int] = field(default_factory=dict)


class OllamaClient:
    """Thin async wrapper around Ollama's local REST API with pooling and feature routing."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        embed_model: str,
        timeout_seconds: float = 120.0,
        keep_alive: str = "24h",
        num_ctx: int = 4096,
        temperature: float = 0.2,
        top_p: float = 0.85,
        num_predict: int = 400,
        fast_model: str | None = None,
        deep_model: str | None = None,
        chat_num_predict: int = 400,
        quiz_num_predict: int = 600,
        plan_num_predict: int = 500,
        deep_num_predict: int = 600,
        default_think: bool = False,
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
        self.fast_model = (fast_model or model).strip() or model
        self.deep_model = (deep_model or model).strip() or model
        self.chat_num_predict = chat_num_predict
        self.quiz_num_predict = quiz_num_predict
        self.plan_num_predict = plan_num_predict
        self.deep_num_predict = deep_num_predict
        self.default_think = default_think

    @classmethod
    def from_settings(cls, settings: Settings) -> OllamaClient:
        return cls(
            base_url=settings.ollama_base_url,
            model=settings.ollama_fast_model or settings.ollama_model,
            embed_model=settings.ollama_embed_model,
            timeout_seconds=settings.ollama_timeout_seconds,
            keep_alive=settings.ollama_keep_alive,
            num_ctx=settings.ollama_num_ctx,
            temperature=settings.ollama_temperature,
            top_p=settings.ollama_top_p,
            num_predict=settings.ollama_chat_num_predict,
            fast_model=settings.ollama_fast_model or settings.ollama_model,
            deep_model=settings.ollama_deep_model or settings.ollama_model,
            chat_num_predict=settings.ollama_chat_num_predict,
            quiz_num_predict=settings.ollama_quiz_num_predict,
            plan_num_predict=settings.ollama_plan_num_predict,
            deep_num_predict=settings.ollama_deep_num_predict,
            default_think=False,
        )

    def _get_pooled_client(self) -> httpx.AsyncClient:
        """Return a per-event-loop pooled AsyncClient so TCP sockets stay warm across requests."""
        loop = asyncio.get_running_loop()
        loop_bucket = _HTTP_CLIENTS_BY_LOOP.get(loop)
        if loop_bucket is None:
            loop_bucket = {}
            _HTTP_CLIENTS_BY_LOOP[loop] = loop_bucket
        client = loop_bucket.get(self.base_url)
        if client is None or client.is_closed:
            client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.timeout_seconds, connect=5.0),
                limits=httpx.Limits(max_connections=16, max_keepalive_connections=8, keepalive_expiry=300.0),
            )
            loop_bucket[self.base_url] = client
        return client

    def _chat_options(self, *, temperature: float | None = None, num_predict: int | None = None) -> dict[str, Any]:
        return {
            "temperature": self.temperature if temperature is None else temperature,
            "top_p": self.top_p,
            "num_ctx": self.num_ctx,
            "num_predict": self.num_predict if num_predict is None else num_predict,
        }

    def for_feature(
        self,
        feature: FeatureKind,
        *,
        think_harder: bool = False,
        resolved_model: str | None = None,
    ) -> OllamaClient:
        """Clone client configured with the right model, num_predict cap, and thinking flag for `feature`."""
        is_deep = feature in {"teach", "interview", "resume", "think_harder"} or think_harder
        chosen_model = resolved_model or (self.deep_model if is_deep else self.fast_model)
        if feature == "quiz":
            cap = self.quiz_num_predict
        elif feature == "plan":
            cap = self.plan_num_predict
        elif is_deep:
            cap = self.deep_num_predict
        else:
            cap = self.chat_num_predict

        return OllamaClient(
            base_url=self.base_url,
            model=chosen_model,
            embed_model=self.embed_model,
            timeout_seconds=self.timeout_seconds,
            keep_alive=self.keep_alive,
            num_ctx=self.num_ctx,
            temperature=self.temperature,
            top_p=self.top_p,
            num_predict=cap,
            fast_model=self.fast_model,
            deep_model=self.deep_model,
            chat_num_predict=self.chat_num_predict,
            quiz_num_predict=self.quiz_num_predict,
            plan_num_predict=self.plan_num_predict,
            deep_num_predict=self.deep_num_predict,
            default_think=think_harder,
        )

    async def resolve_available_model(self, preferred: str) -> str:
        """Return `preferred` if installed in Ollama, otherwise fall back to `self.fast_model`."""
        if not preferred or preferred == self.fast_model:
            return self.fast_model
        now = time.monotonic()
        cached = _TAGS_CACHE.get(self.base_url)
        if cached is not None and (now - cached[0]) < 60.0:
            installed = cached[1]
        else:
            try:
                client = self._get_pooled_client()
                resp = await client.get(f"{self.base_url}/api/tags", timeout=3.0)
                resp.raise_for_status()
                installed = {str(m.get("name", "")) for m in resp.json().get("models", [])}
                _TAGS_CACHE[self.base_url] = (now, installed)
            except (httpx.HTTPError, ValueError):
                return self.fast_model

        if preferred in installed or f"{preferred}:latest" in installed:
            return preferred
        base = preferred.split(":")[0]
        if any(tag == preferred or tag.split(":")[0] == base for tag in installed):
            return preferred
        return self.fast_model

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
            client = self._get_pooled_client()
            resp = await client.get(f"{self.base_url}/api/tags", timeout=5.0)
            resp.raise_for_status()
            data = resp.json()
            models = [m.get("name", "") for m in data.get("models", [])]
            _TAGS_CACHE[self.base_url] = (time.monotonic(), set(models))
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

    async def warmup(self) -> dict[str, Any]:
        """Preload fast chat & embed models into memory with a 1-token request so cold latency stays near zero."""
        started = time.perf_counter()
        result: dict[str, Any] = {"model": self.fast_model, "embed_model": self.embed_model, "ok": False}
        try:
            client = self._get_pooled_client()
            chat_resp = await client.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": self.fast_model,
                    "messages": [{"role": "user", "content": "hi"}],
                    "stream": False,
                    "keep_alive": self.keep_alive,
                    "think": False,
                    "options": {"num_ctx": self.num_ctx, "num_predict": 1, "temperature": 0.0},
                },
                timeout=60.0,
            )
            chat_resp.raise_for_status()
            await client.post(
                f"{self.base_url}/api/embed",
                json={"model": self.embed_model, "input": "sensei", "keep_alive": self.keep_alive},
                timeout=30.0,
            )
            result["ok"] = True
            result["elapsed_s"] = round(time.perf_counter() - started, 2)
            logger.info("Ollama warmup complete in %.2fs (model=%s, keep_alive=%s)", result["elapsed_s"], self.fast_model, self.keep_alive)
        except (httpx.HTTPError, ValueError) as exc:
            result["error"] = str(exc)
            logger.warning("Ollama warmup skipped: %s", exc)
        return result

    async def embed(self, text: str) -> list[float]:
        """Request a vector embedding from Ollama (/api/embed with /api/embeddings fallback)."""
        try:
            client = self._get_pooled_client()
            timeout = min(self.timeout_seconds, 30.0)
            resp = await client.post(
                f"{self.base_url}/api/embed",
                json={"model": self.embed_model, "input": text, "keep_alive": self.keep_alive},
                timeout=timeout,
            )
            if resp.status_code == 404:
                legacy = await client.post(
                    f"{self.base_url}/api/embeddings",
                    json={"model": self.embed_model, "prompt": text, "keep_alive": self.keep_alive},
                    timeout=timeout,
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
        think: bool | None = None,
    ) -> str:
        """Send a non-streaming chat request to Ollama and return the full reply text."""
        effective_think = self.default_think if think is None else think
        cache_key = (self.base_url, self.model)
        if effective_think and _THINK_SUPPORTED_CACHE.get(cache_key) is False:
            effective_think = False

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "keep_alive": self.keep_alive,
            "think": effective_think,
            "options": self._chat_options(temperature=temperature, num_predict=num_predict),
        }
        if format_json:
            payload["format"] = "json"

        try:
            client = self._get_pooled_client()
            resp = await client.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout_seconds)
            if resp.status_code == 400 and "think" in resp.text.lower():
                if effective_think:
                    _THINK_SUPPORTED_CACHE[cache_key] = False
                payload.pop("think", None)
                resp = await client.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout_seconds)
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

    async def stream_chat(
        self,
        messages: list[dict[str, str]],
        *,
        num_predict: int | None = None,
        temperature: float | None = None,
        think: bool | None = None,
        stats_out: dict[str, Any] | None = None,
    ) -> AsyncIterator[str]:
        """Stream assistant response tokens from Ollama /api/chat and record timing stats into `stats_out`."""
        started = time.perf_counter()
        client = self._get_pooled_client()
        effective_think = self.default_think if think is None else think
        cache_key = (self.base_url, self.model)
        if effective_think and _THINK_SUPPORTED_CACHE.get(cache_key) is False:
            effective_think = False

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "keep_alive": self.keep_alive,
            "think": effective_think,
            "options": self._chat_options(temperature=temperature, num_predict=num_predict),
        }
        try:
            stream_ctx = client.stream("POST", f"{self.base_url}/api/chat", json=payload, timeout=self.timeout_seconds)
            response = await stream_ctx.__aenter__()
            if response.status_code == 400:
                body = (await response.aread()).decode("utf-8", errors="replace")
                await stream_ctx.__aexit__(None, None, None)
                if "think" in body.lower():
                    if effective_think:
                        _THINK_SUPPORTED_CACHE[cache_key] = False
                    payload.pop("think", None)
                    stream_ctx = client.stream(
                        "POST", f"{self.base_url}/api/chat", json=payload, timeout=self.timeout_seconds
                    )
                    response = await stream_ctx.__aenter__()
                else:
                    raise OllamaUnavailableError(self._format_http_error(response.status_code, body))
        except httpx.TimeoutException as exc:
            raise OllamaUnavailableError(
                f"Ollama timed out after {self.timeout_seconds:.0f}s for model '{self.model}'. "
                "Try a shorter prompt or retry."
            ) from exc
        except httpx.HTTPError as exc:
            raise OllamaUnavailableError(
                f"Could not connect to Ollama at {self.base_url} (model '{self.model}'): {exc}"
            ) from exc

        if response.status_code >= 400:
            body = (await response.aread()).decode("utf-8", errors="replace")
            await stream_ctx.__aexit__(None, None, None)
            raise OllamaUnavailableError(self._format_http_error(response.status_code, body))

        async def _token_generator() -> AsyncIterator[str]:
            ttft_s: float | None = None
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
                        if ttft_s is None:
                            ttft_s = time.perf_counter() - started
                        yield token
                    if chunk.get("done"):
                        total_s = time.perf_counter() - started
                        load_s = float(chunk.get("load_duration") or 0) / 1e9
                        eval_count = int(chunk.get("eval_count") or 0)
                        eval_dur_s = float(chunk.get("eval_duration") or 0) / 1e9
                        prompt_toks = int(chunk.get("prompt_eval_count") or 0)
                        tps = round(eval_count / eval_dur_s, 2) if eval_dur_s > 0 else 0.0
                        if stats_out is not None:
                            stats_out.update(
                                {
                                    "model": self.model,
                                    "prompt_tokens": prompt_toks,
                                    "output_tokens": eval_count,
                                    "ttft_s": round(ttft_s if ttft_s is not None else total_s, 3),
                                    "total_s": round(total_s, 3),
                                    "tps": tps,
                                    "load_s": round(load_s, 3),
                                    "cold": load_s > 0.5,
                                }
                            )
                        break
            except httpx.TimeoutException as exc:
                raise OllamaUnavailableError(
                    f"Ollama stream timed out after {self.timeout_seconds:.0f}s."
                ) from exc
            finally:
                await stream_ctx.__aexit__(None, None, None)

        return _token_generator()


def client_for_feature(
    ollama_client: Any,
    feature: FeatureKind,
    *,
    think_harder: bool = False,
) -> Any:
    """Return a feature-tuned OllamaClient when real client is passed, or pass test doubles through untouched."""
    if ollama_client is not None and hasattr(ollama_client, "for_feature"):
        return ollama_client.for_feature(feature, think_harder=think_harder)
    return ollama_client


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
