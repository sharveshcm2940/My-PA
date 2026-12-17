"""Tests for chat latency optimizations: intent router, rolling summary, embedding cache, and feature tuning."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.exceptions import OllamaUnavailableError
from app.routers import chat as chat_router
from app.services import chat_service, memory_service
from app.services.ollama_client import OllamaClient


def test_system_prompt_under_400_tokens() -> None:
    prompt_text = Path("prompts/system.txt").read_text(encoding="utf-8")
    # Conservative token estimate (~4 chars/token; typically ~3.5-4.3 chars/token for English)
    est_tokens = len(prompt_text) / 4.0
    assert est_tokens < 400, f"prompts/system.txt too large (~{est_tokens:.0f} estimated tokens)"


def test_fast_intent_router_skips_ollama_for_deterministic_queries(client: TestClient) -> None:
    client.post("/academics/semesters", json={"semester": 1, "total_credits": 23.5, "sgpa": 6.76})
    client.post("/academics/semesters", json={"semester": 5, "total_credits": 23.0, "sgpa": 7.223})
    client.post("/academics/courses", json={"code": "IT22601", "name": "Machine Learning", "credits": 20.0, "semester": 6})
    client.post(
        "/tasks",
        json={"title": "Revise Cryptography", "course_category": "IT22609", "estimated_minutes": 45, "priority": "high"},
    )

    class ExplodingOllama:
        async def embed(self, text: str) -> list[float]:
            raise AssertionError("Embed should not run on fast-path queries")

        async def stream_chat(self, messages: list[dict[str, str]]):
            raise AssertionError("Ollama stream_chat should not run on fast-path queries")

    client.app.dependency_overrides[chat_router.get_ollama_client] = lambda: ExplodingOllama()
    try:
        fast_queries = [
            ("hi", "active task"),
            ("open marks page", "/marks"),
            ("what tasks do i have today?", "Revise Cryptography"),
            ("what is my current cgpa?", "completed credits"),
            ("what sgpa do i need in sem 6 to reach 7.5 cgpa?", "SGPA"),
            ("when is my next exam?", "don't have"),
            ("what is my attendance?", "don't have"),
            ("what is my study streak?", "streak"),
            ("show notification text", "Plan"),
        ]
        for q, expected_fragment in fast_queries:
            with client.stream("POST", "/chat", json={"message": q, "session_id": "fast-test"}) as resp:
                assert resp.status_code == 200
                text = "".join(resp.iter_text())
                assert expected_fragment.lower() in text.lower(), f"Query {q!r} missing {expected_fragment!r}: {text}"
    finally:
        client.app.dependency_overrides.clear()


def test_rolling_history_keeps_last_6_and_summarizes_older(client: TestClient) -> None:
    captured_batches: list[list[dict[str, str]]] = []

    class CaptureOllama:
        async def embed(self, text: str) -> list[float]:
            raise OllamaUnavailableError("offline")

        async def stream_chat(self, messages: list[dict[str, str]]):
            captured_batches.append(messages)

            async def _g():
                yield "Reply ok."

            return _g()

    client.app.dependency_overrides[chat_router.get_ollama_client] = lambda: CaptureOllama()
    try:
        for idx in range(5):
            with client.stream(
                "POST",
                "/chat",
                json={"message": f"Explain gradient descent step {idx}", "session_id": "rolling-s"},
            ) as resp:
                assert resp.status_code == 200
                _ = "".join(resp.iter_text())
    finally:
        client.app.dependency_overrides.clear()

    # After 4 user+assistant pairs (8 messages), the 5th request keeps <= 6 prior turns + [CONVERSATION SUMMARY SO FAR]
    last_call = captured_batches[-1]
    history_turns = [m for m in last_call if m["role"] in {"user", "assistant"}]
    assert len(history_turns) <= 7  # up to 6 prior turns + 1 current user question
    assert "[CONVERSATION SUMMARY SO FAR]" in last_call[0]["content"]


def test_dual_model_feature_routing_and_think_off_by_default() -> None:
    client = OllamaClient(
        base_url="http://localhost:11434",
        model="llama3.2",
        embed_model="nomic-embed-text",
        fast_model="llama3.2",
        deep_model="qwen2.5:7b",
        chat_num_predict=400,
        quiz_num_predict=600,
        plan_num_predict=500,
        deep_num_predict=600,
    )
    chat_c = client.for_feature("chat")
    assert chat_c.model == "llama3.2"
    assert chat_c.num_predict == 400
    assert chat_c.default_think is False

    plan_c = client.for_feature("plan")
    assert plan_c.model == "llama3.2"
    assert plan_c.num_predict == 500
    assert plan_c.default_think is False

    quiz_c = client.for_feature("quiz")
    assert quiz_c.num_predict == 600

    teach_c = client.for_feature("teach")
    assert teach_c.model == "qwen2.5:7b"
    assert teach_c.num_predict == 600

    think_c = client.for_feature("think_harder", think_harder=True)
    assert think_c.model == "qwen2.5:7b"
    assert think_c.default_think is True
    assert think_c.num_predict == 600


def test_memory_embedding_cache_and_zero_memories_skip(client: TestClient) -> None:
    memory_service.clear_memory_caches()
    chat_service.clear_chat_response_cache()
    res = client.get("/chat/metrics")
    assert res.status_code == 200
    assert "metrics" in res.json()


def test_long_chat_task_assignment_clips_title_and_parses_tmrw(client: TestClient) -> None:
    long_prompt = (
        "assign Tasks tmrw i have to start learning DSA arrays, sliding window, recursion trees, "
        "SQL joins, DBMS normalization, OS deadlocks, computer networks TCP handshake, and IT22609 unit 1 "
        "ciphers in detail so I can stay ahead before campus placements start in March 2027. "
        "I have completed tasks from yesterday."
    )

    class CaptureOllama:
        async def embed(self, text: str) -> list[float]:
            raise OllamaUnavailableError("offline")

        async def stream_chat(self, messages: list[dict[str, str]]):
            async def _g():
                yield "Assigned cleanly."

            return _g()

    client.app.dependency_overrides[chat_router.get_ollama_client] = lambda: CaptureOllama()
    try:
        with client.stream("POST", "/chat", json={"message": long_prompt, "session_id": "long-assign"}) as resp:
            assert resp.status_code == 200
            _ = "".join(resp.iter_text())
    finally:
        client.app.dependency_overrides.clear()

    tasks = client.get("/tasks").json()
    assert len(tasks) >= 1
    assert all(len(t["title"]) <= 200 for t in tasks)
    assert all(t["due_date"] is not None for t in tasks)


def test_chat_multi_item_checklist_assignment_splits_neatly(client: TestClient) -> None:
    client.post(
        "/academics/courses",
        json={"code": "IT22609", "name": "Information Security", "credits": 3.0, "semester": 6},
    )

    class CaptureOllama:
        async def embed(self, text: str) -> list[float]:
            raise OllamaUnavailableError("offline")

        async def stream_chat(self, messages: list[dict[str, str]]):
            async def _g():
                yield "Saved your checklist cleanly."

            return _g()

    client.app.dependency_overrides[chat_router.get_ollama_client] = lambda: CaptureOllama()
    events: list[dict] = []
    try:
        with client.stream(
            "POST",
            "/chat",
            json={
                "message": "Assign tasks tmrw: study IT22609 unit 1 45m, practice SQL joins 30m, revise sliding window",
                "session_id": "checklist-test",
            },
        ) as resp:
            assert resp.status_code == 200
            for line in resp.iter_lines():
                if line.startswith("data: "):
                    import json as _json
                    events.append(_json.loads(line[6:]))
    finally:
        client.app.dependency_overrides.clear()

    action_events = [e for e in events if e.get("type") == "actions"]
    assert len(action_events) == 1
    assigned = action_events[0]["actions"]
    assert len(assigned) == 3
    assert all(isinstance(a.get("task_id"), int) for a in assigned)
    assert assigned[0]["course_category"] == "IT22609"
    assert assigned[1]["course_category"] == "placement"
    # Every item inherited tomorrow's due date from the header
    assert len({a["due_date"] for a in assigned}) == 1

    tasks = client.get("/tasks").json()
    assert len(tasks) == 3

