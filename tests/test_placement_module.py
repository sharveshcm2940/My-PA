"""Tests for diagnostic, 12-week roadmap, adaptive daily practice, coding mentor, mock interviews, cutoff warnings, and resume review."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.exceptions import OllamaUnavailableError
from app.routers import placement as placement_router


class _OfflineOllama:
    async def chat_once(self, messages: list[dict[str, str]]) -> str:
        raise OllamaUnavailableError("offline")


def test_diagnostic_15_questions_and_12_week_roadmap(client: TestClient) -> None:
    start = client.post("/placement/diagnostic/start")
    assert start.status_code == 201
    diag = start.json()
    assert diag["total_questions"] == 15
    categories = {q["category"] for q in diag["questions"]}
    assert categories == {"aptitude", "dsa", "core_cs", "sql", "hr", "communication"}

    # Answer aptitude + SQL well, fail DSA + core_cs -> roadmap should prioritize weak topics
    answers = [
        "36 km/h",
        "8 days",
        "1/6",
        "no idea",
        "cannot write loop",
        "forgot",
        "not sure",
        "not sure",
        "not sure",
        "WHERE filters rows before GROUP BY and HAVING filters groups",
        "SELECT MAX(salary) FROM Employees WHERE salary < (SELECT MAX(salary) FROM Employees)",
        "I fixed the bug and added a regression test",
        "I want to learn in a team and own production systems",
        "Client sends HTTP request and server returns data response",
        "Share exact error, steps to reproduce, and what I already tried",
    ]
    sub = client.post(f"/placement/diagnostic/{diag['diagnostic_id']}/submit", json={"answers": answers})
    assert sub.status_code == 200
    body = sub.json()
    scores = {s["category"]: s["percentage"] for s in body["topic_scores"]}
    assert scores["aptitude"] == 100.0
    assert scores["sql"] == 100.0
    assert scores["dsa"] == 0.0
    assert scores["core_cs"] == 0.0
    assert len(body["roadmap"]["weeks"]) == 12
    # Early weeks must target weakest areas (dsa / core_cs)
    week1_focus = set(body["roadmap"]["weeks"][0]["focus_categories"])
    assert week1_focus & {"dsa", "core_cs"}

    fetched = client.get("/placement/roadmap")
    assert fetched.status_code == 200
    assert len(fetched.json()["weeks"]) == 12


def test_daily_practice_set_adapts_difficulty_to_recent_results(client: TestClient) -> None:
    # Seed 2 independent 'easy' DSA solves -> DSA should adapt UP to 'medium'
    for title in ("Reverse String", "Valid Anagram"):
        client.post(
            "/placement/practice",
            json={
                "category": "dsa",
                "title": title,
                "difficulty": "easy",
                "minutes_spent": 20,
                "solved": True,
                "solved_without_ai": True,
            },
        )
    # Seed 1 failed 'medium' aptitude -> aptitude should step DOWN to 'easy'
    client.post(
        "/placement/practice",
        json={
            "category": "aptitude",
            "title": "Probability Set",
            "difficulty": "medium",
            "minutes_spent": 25,
            "solved": False,
            "solved_without_ai": True,
        },
    )

    gen = client.post("/placement/daily-practice/generate?practice_date=2026-12-13")
    assert gen.status_code == 200
    items = {i["category"]: i for i in gen.json()["items"]}
    assert set(items.keys()) == {"aptitude", "dsa", "core_cs"}
    assert items["dsa"]["difficulty"] == "medium"
    assert items["aptitude"]["difficulty"] == "easy"
    assert items["core_cs"]["difficulty"] == "easy"

    # Submit daily practice completion -> logs results into practice_logs
    sub = client.post(
        "/placement/daily-practice/2026-12-13/submit",
        json={
            "results": [
                {"category": "aptitude", "solved": True, "solved_without_ai": True, "minutes_spent": 15},
                {"category": "dsa", "solved": True, "solved_without_ai": True, "minutes_spent": 35},
                {"category": "core_cs", "solved": False, "solved_without_ai": True, "minutes_spent": 20},
            ]
        },
    )
    assert sub.status_code == 200
    assert sub.json()["status"] == "completed"
    logs = client.get("/placement/practice").json()
    assert len(logs) == 6


def test_coding_mentor_strictly_enforces_hint_ladder(client: TestClient) -> None:
    client.app.dependency_overrides[placement_router._get_ollama_client] = lambda: _OfflineOllama()
    try:
        start = client.post(
            "/placement/mentor/start",
            json={
                "problem_title": "Two Sum",
                "problem_statement": "Find two indices in nums that add up to target.",
                "language": "python",
            },
        )
        assert start.status_code == 201
        session = start.json()
        sid = session["id"]
        assert session["stage_unlocked"] == 0
        assert session["revealed_content"] == {}
        assert session["next_stage_name"] == "hint_1"

        # Jumping straight to 'code' or 'approach' must be blocked
        jump_code = client.post(f"/placement/mentor/{sid}/reveal", json={"requested_stage": "code"})
        assert jump_code.status_code == 422
        assert "hint_1" in jump_code.json()["error"]["message"]

        jump_approach = client.post(f"/placement/mentor/{sid}/reveal", json={"requested_stage": "approach"})
        assert jump_approach.status_code == 422

        # Step 1 -> hint_1 (no code)
        s1 = client.post(f"/placement/mentor/{sid}/reveal", json={}).json()
        assert s1["current_stage_name"] == "hint_1"
        assert "hint_1" in s1["revealed_content"]
        assert "def solve" not in s1["revealed_content"]["hint_1"]

        # Step 2 -> hint_2
        s2 = client.post(f"/placement/mentor/{sid}/reveal", json={"requested_stage": "hint_2"}).json()
        assert s2["current_stage_name"] == "hint_2"

        # Step 3 -> approach
        s3 = client.post(f"/placement/mentor/{sid}/reveal", json={"requested_stage": "approach"}).json()
        assert s3["current_stage_name"] == "approach"

        # Step 4 -> code (unlocked only after all prior stages)
        s4 = client.post(f"/placement/mentor/{sid}/reveal", json={"requested_stage": "code"}).json()
        assert s4["current_stage_name"] == "code"
        assert s4["next_stage_name"] is None
        assert "def " in s4["revealed_content"]["code"]
    finally:
        client.app.dependency_overrides.clear()


def test_mock_interview_followups_and_feedback(client: TestClient) -> None:
    client.app.dependency_overrides[placement_router._get_ollama_client] = lambda: _OfflineOllama()
    try:
        started = client.post(
            "/placement/interviews/start",
            json={
                "interview_type": "dsa",
                "target_role": "Full Stack Developer",
                "company_name": "Acme Corp",
                "max_questions": 2,
            },
        )
        assert started.status_code == 201
        iv = started.json()
        assert iv["status"] == "in_progress"
        assert iv["current_question"]

        # Turn 1 -> gets a strict follow-up question
        r1 = client.post(
            f"/placement/interviews/{iv['id']}/respond",
            json={"answer": "I would maybe use two nested loops to check all pairs."},
        ).json()
        assert r1["status"] == "in_progress"
        assert r1["questions_asked"] == 2
        assert "complexity" in r1["current_question"].lower()

        # Turn 2 -> finishes and returns correctness, clarity, confidence scores
        r2 = client.post(
            f"/placement/interviews/{iv['id']}/respond",
            json={
                "answer": "Using a hash map gives O(N) time and O(N) space; empty arrays return [-1, -1]."
            },
        ).json()
        assert r2["status"] == "completed"
        fb = r2["feedback"]
        assert 0 <= fb["correctness_score"] <= 10
        assert 0 <= fb["clarity_score"] <= 10
        assert 0 <= fb["confidence_score"] <= 10
        assert fb["overall_verdict"]

        # Verify unified mock_results log created
        mocks = client.get("/placement/mocks").json()
        assert len(mocks) == 1
    finally:
        client.app.dependency_overrides.clear()


def test_company_tracker_warns_when_cgpa_below_cutoff(client: TestClient) -> None:
    # Record 7.1 CGPA
    client.post(
        "/academics/semesters",
        json={"semester": 5, "total_credits": 112.0, "sgpa": 7.1, "status": "completed"},
    )

    eligible = client.post(
        "/placement/companies",
        json={
            "company_name": "Alpha Systems",
            "role": "Software Engineer",
            "min_cgpa": 7.0,
            "deadline_date": "2027-03-05",
            "rounds": ["OA", "Tech 1", "HR"],
        },
    ).json()
    assert eligible["meets_cutoff"] is True
    assert eligible["cutoff_warning"] is None
    assert eligible["rounds"] == ["OA", "Tech 1", "HR"]

    ineligible = client.post(
        "/placement/companies",
        json={
            "company_name": "Beta Quant",
            "role": "ML Engineer",
            "min_cgpa": 7.5,
            "deadline_date": "2027-03-10",
            "rounds": ["OA", "Tech 1", "Tech 2", "HR"],
        },
    ).json()
    assert ineligible["meets_cutoff"] is False
    assert ineligible["cutoff_warning"] is not None
    assert "7.10" in ineligible["cutoff_warning"]
    assert "7.50" in ineligible["cutoff_warning"]

    summary = client.get("/placement/summary").json()
    assert len(summary["cutoff_warnings"]) == 1


def test_resume_review_returns_line_by_line_fixes(client: TestClient) -> None:
    client.app.dependency_overrides[placement_router._get_ollama_client] = lambda: _OfflineOllama()
    try:
        resume = (
            "PROJECTS\n"
            "- Worked on a chatbot project for college queries.\n"
            "- Built an AI resume matcher app for students.\n"
            "- Implemented FastAPI REST endpoints with SQLite and 35 pytest integration tests.\n"
        )
        resp = client.post(
            "/placement/resume-review",
            json={"resume_text": resume, "target_role": "AI/ML and Full Stack Developer"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["total_lines_checked"] == 4
        fix_lines = {f["line_number"]: f for f in data["fixes"]}
        assert 2 in fix_lines  # "Worked on..." flagged
        assert 3 in fix_lines  # unquantified AI app bullet flagged
        assert 4 not in fix_lines  # concrete quantified bullet passes
    finally:
        client.app.dependency_overrides.clear()
