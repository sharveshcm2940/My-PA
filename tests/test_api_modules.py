"""Integration tests for Tasks, Placement, Memory, and streaming Chat endpoints."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.exceptions import OllamaUnavailableError
from app.routers import chat as chat_router
from app.routers import memory as memory_router
from app.services.tasks_service import advance_due_date


def test_recurring_task_advances_monthly_clamped() -> None:
    assert advance_due_date("2026-01-31", "monthly") == "2026-02-28"
    assert advance_due_date("2026-12-13", "daily") == "2026-12-14"
    assert advance_due_date("2026-12-13", "weekly") == "2026-12-20"


def test_tasks_crud_and_recurrence_spawning(client: TestClient) -> None:
    missing_est = client.post(
        "/tasks",
        json={"title": "Revise SVM math", "course_category": "IT22601"},
    )
    assert missing_est.status_code == 422
    assert missing_est.json()["error"]["code"] == "missing_time_estimate"
    assert "how many minutes" in missing_est.json()["error"]["message"].lower()

    today_ist = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    created = client.post(
        "/tasks",
        json={
            "title": "Solve 2 array problems without AI",
            "course_category": "placement",
            "due_date": today_ist.isoformat(),
            "priority": "high",
            "estimated_minutes": 45,
            "recurrence": "daily",
        },
    )
    assert created.status_code == 201
    task_id = created.json()["id"]

    completed = client.patch(f"/tasks/{task_id}", json={"status": "completed"})
    assert completed.status_code == 200
    next_id = completed.json()["spawned_next_task_id"]
    assert next_id is not None

    next_task = client.get(f"/tasks/{next_id}").json()
    assert next_task["status"] == "pending"
    assert next_task["due_date"] == (today_ist + timedelta(days=1)).isoformat()

    del_resp = client.delete(f"/tasks/{next_id}")
    assert del_resp.status_code == 204
    assert client.get(f"/tasks/{next_id}").status_code == 404


def test_placement_module_crud_and_summary(client: TestClient) -> None:
    topic = client.post(
        "/placement/topics",
        json={"name": "Arrays & Two Pointers", "category": "dsa", "proficiency": 25, "status": "learning"},
    )
    assert topic.status_code == 201
    topic_id = topic.json()["id"]

    log = client.post(
        "/placement/practice",
        json={
            "topic_id": topic_id,
            "title": "Second Largest Element",
            "platform": "local",
            "difficulty": "easy",
            "minutes_spent": 20,
            "solved": True,
            "solved_without_ai": True,
        },
    )
    assert log.status_code == 201
    assert log.json()["topic_name"] == "Arrays & Two Pointers"

    mock = client.post(
        "/placement/mocks",
        json={
            "title": "DSA Baseline Mock 1",
            "company_or_type": "Product OA",
            "mock_date": "2026-12-13",
            "score": 18,
            "max_score": 30,
            "weak_areas": "loops, edge cases",
        },
    )
    assert mock.status_code == 201
    assert mock.json()["percentage"] == 60.0

    comp = client.post(
        "/placement/companies",
        json={
            "company_name": "Acme Labs",
            "role": "Software Engineer",
            "status": "target",
            "min_cgpa": 7.0,
            "deadline_date": "2027-03-01",
        },
    )
    assert comp.status_code == 201

    summary = client.get("/placement/summary").json()
    assert summary["total_topics"] == 1
    assert summary["practice_stats"]["independent_count"] == 1
    assert len(summary["companies"]) == 1


def test_memory_offline_fallback_and_semantic_search(client: TestClient) -> None:
    class OfflineOllama:
        async def embed(self, text: str) -> list[float]:
            raise OllamaUnavailableError("offline")

    client.app.dependency_overrides[memory_router._get_ollama_client] = lambda: OfflineOllama()
    try:
        m1 = client.post(
            "/memory",
            json={
                "kind": "note",
                "title": "Weakness diagnosis",
                "content": "Struggles with writing array and loop logic without AI assistance.",
                "tags": "placement,coding",
            },
        )
        assert m1.status_code == 201
        assert m1.json()["embedding_source"] == "local_hash"

        m2 = client.post(
            "/memory",
            json={
                "kind": "note",
                "title": "Sem 6 Information Security",
                "content": "Symmetric encryption, AES block modes, and RSA key exchange.",
                "tags": "IT22609",
            },
        )
        assert m2.status_code == 201

        search = client.get("/memory/search?q=RSA%20encryption%20security&top_k=2")
        assert search.status_code == 200
        results = search.json()
        assert len(results) == 2
        assert results[0]["title"] == "Sem 6 Information Security"
    finally:
        client.app.dependency_overrides.clear()


def test_chat_streaming_injects_context_and_persists_history(client: TestClient) -> None:
    captured_messages: list[dict[str, str]] = []

    class FakeOllama:
        async def embed(self, text: str) -> list[float]:
            raise OllamaUnavailableError("use local hash")

        async def chat_once(self, messages: list[dict[str, str]]) -> str:
            return "- Action committed: write second-largest array logic without AI."

        async def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
            captured_messages.extend(messages)

            async def _gen() -> AsyncIterator[str]:
                yield "1. Write second-largest array code "
                yield "(15 min).\n"
                yield "Next 10 minutes: Open a blank file and code the loop."

            return _gen()

    # Seed student data for context injection
    c_id = client.post(
        "/academics/courses",
        json={"code": "IT22601", "name": "Machine Learning", "credits": 3.0, "semester": 6},
    ).json()["id"]
    client.post(
        "/academics/assessments",
        json={
            "course_id": c_id,
            "title": "Quiz 1",
            "exam_date": "2026-12-20",
            "max_marks": 20.0,
            "marks_obtained": 16.0,
            "weightage": 10.0,
            "status": "completed",
        },
    )
    client.post(
        "/academics/assessments",
        json={
            "course_id": c_id,
            "title": "Midterm Exam",
            "exam_date": "2027-01-15",
            "max_marks": 50.0,
            "weightage": 25.0,
            "status": "upcoming",
        },
    )
    client.post(
        "/tasks",
        json={
            "title": "Practice array logic without AI",
            "course_category": "placement",
            "due_date": "2026-12-13",
            "priority": "urgent",
            "estimated_minutes": 30,
        },
    )

    client.app.dependency_overrides[chat_router.get_ollama_client] = lambda: FakeOllama()
    client.app.dependency_overrides[memory_router._get_ollama_client] = lambda: FakeOllama()
    try:
        client.post(
            "/memory",
            json={
                "kind": "note",
                "title": "Placement timeline",
                "content": "Campus placements start March 2027 for AI/ML and Full Stack roles.",
            },
        )

        with client.stream(
            "POST",
            "/chat",
            json={"message": "what should I do now?", "session_id": "s1"},
        ) as response:
            assert response.status_code == 200
            raw_body = "".join(response.iter_text())

        events = [
            json.loads(line.removeprefix("data: "))
            for line in raw_body.splitlines()
            if line.startswith("data: ")
        ]
        token_text = "".join(e["content"] for e in events if e["type"] == "token")
        assert "1. Write second-largest array code (15 min)." in token_text
        assert events[-1]["type"] == "done"

        # Verify system prompt and context injection
        system_msg = captured_messages[0]["content"]
        assert "iduppu azhagi" in system_msg
        assert "Practice array logic without AI" in system_msg
        assert "Midterm Exam" in system_msg
        assert "16.0/20.0" in system_msg
        assert "Placement timeline" in system_msg

        # Verify history persisted
        hist = client.get("/chat/history/s1").json()
        assert len(hist) == 2
        assert hist[0]["role"] == "user"
        assert hist[1]["role"] == "assistant"
        assert "Next 10 minutes" in hist[1]["content"]

        # Summarize the session into long-term memory
        summary_resp = client.post(
            "/memory/summarize-session",
            json={"session_id": "s1", "title": "Initial action session"},
        )
        assert summary_resp.status_code == 201
        assert summary_resp.json()["kind"] == "conversation_summary"
    finally:
        client.app.dependency_overrides.clear()


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "ollama" in body


def test_chat_returns_503_when_ollama_down(client: TestClient) -> None:
    class DeadOllama:
        async def embed(self, text: str) -> list[float]:
            raise OllamaUnavailableError("down")

        async def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
            raise OllamaUnavailableError("Ollama is not running on localhost:11434")

    client.app.dependency_overrides[chat_router.get_ollama_client] = lambda: DeadOllama()
    try:
        # Greetings resolve fast in code even offline; LLM-routed prompts must fail cleanly with 503.
        resp = client.post(
            "/chat",
            json={"message": "Explain RSA encryption with a concrete example", "session_id": "s_err"},
        )
        assert resp.status_code == 503
        assert resp.json()["error"]["code"] == "ollama_unavailable"
    finally:
        client.app.dependency_overrides.clear()
