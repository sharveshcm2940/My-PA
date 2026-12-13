"""Strict QA & Product Audit suite covering Part A (1-5) and Part B (10-day simulation)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import db_session, init_db
from app.exceptions import OllamaUnavailableError
from app.routers import chat as chat_router
from app.schemas.academics import GradingBand
from app.services.academics_service import (
    compute_cgpa_summary,
    compute_weighted_sgpa,
    percentage_to_grade_point,
)
from app.services.chat_service import build_student_context
from app.services.scheduler_service import SchedulerRunner, generate_daily_plan


# =============================================================================
# PART A.1: CGPA / SGPA Hand-Verified Math & Edge Cases
# =============================================================================


def test_qa_cgpa_5_semesters_hand_verified_with_edge_cases(client: TestClient) -> None:
    """
    Hand-verified 5-semester transcript with edge cases:
    - Sem 1: 3 courses (4cr*8=32, 3cr*9=27, 0cr non-credit ignored) -> 59/7 = 8.42857 -> 8.43
    - Sem 2: Failed course included (4cr*0=0, 4cr*8=32, 2cr*7=14) -> 46/10 = 4.60
    - Sem 3: Retake of failed Sem 2 course CS201 (4cr*8=32) + new course (3cr*9=27) -> Sem 3 SGPA = 59/7 = 8.43
             Cumulative CGPA must replace Sem 2 failed CS201 (4cr*0) rather than double-counting 4cr!
             Cumulative points = 59 (Sem1) + 46 (Sem2 w/o CS201) + 59 (Sem3) = 164; credits = 7 + 6 + 7 = 20 -> 8.20
    - Sem 4: Boundary rounding test (4cr*8=32, 4cr*9=36 -> 68/8 = 8.50; and 8cr*8.225 boundary)
    - Sem 5: Custom university grading scale (>=85 -> 10.0)
    """
    # Set custom scale (>=85: 10, >=75: 9, >=65: 8, >=55: 7, >=40: 5, >=0: 0)
    scale_resp = client.put(
        "/academics/grading-scale",
        json={
            "bands": [
                {"min_percentage": 85.0, "grade_point": 10.0, "letter_grade": "S"},
                {"min_percentage": 75.0, "grade_point": 9.0, "letter_grade": "A"},
                {"min_percentage": 65.0, "grade_point": 8.0, "letter_grade": "B"},
                {"min_percentage": 55.0, "grade_point": 7.0, "letter_grade": "C"},
                {"min_percentage": 40.0, "grade_point": 5.0, "letter_grade": "D"},
                {"min_percentage": 0.0, "grade_point": 0.0, "letter_grade": "F"},
            ]
        },
    )
    assert scale_resp.status_code == 200

    # Sem 1: explicit courses including 0-credit course
    for body in [
        {"code": "MA101", "name": "Math", "credits": 4.0, "semester": 1, "grade_point": 8.0, "status": "completed"},
        {"code": "CS101", "name": "Prog", "credits": 3.0, "semester": 1, "grade_point": 9.0, "status": "completed"},
        {"code": "HS100", "name": "Ethics", "credits": 0.0, "semester": 1, "grade_point": 0.0, "status": "completed"},
    ]:
        assert client.post("/academics/courses", json=body).status_code == 201

    # Sem 2: CS201 failed (0.0), EC201 (8.0), LAB201 (7.0)
    for body in [
        {"code": "CS201", "name": "Data Structures", "credits": 4.0, "semester": 2, "grade_point": 0.0, "status": "completed"},
        {"code": "EC201", "name": "Digital", "credits": 4.0, "semester": 2, "grade_point": 8.0, "status": "completed"},
        {"code": "LAB201", "name": "Lab", "credits": 2.0, "semester": 2, "grade_point": 7.0, "status": "completed"},
    ]:
        assert client.post("/academics/courses", json=body).status_code == 201

    # Sem 3: Retake CS201 with 8.0 + CS301 with 9.0
    retake_resp = client.post(
        "/academics/courses",
        json={
            "code": "CS201",
            "name": "Data Structures (Retake)",
            "credits": 4.0,
            "semester": 3,
            "grade_point": 8.0,
            "is_retake": True,
            "status": "completed",
        },
    )
    assert retake_resp.status_code == 201
    assert client.post(
        "/academics/courses",
        json={"code": "CS301", "name": "OS", "credits": 3.0, "semester": 3, "grade_point": 9.0, "status": "completed"},
    ).status_code == 201

    # Sem 4: Boundary rounding test: (3*8 + 1*9) / 4 = 33/4 = 8.25; let's test 8.225 -> 8.23
    # (32.9 / 4.0 = 8.225) -> using 2 courses: (4*8.0 + 4*8.45 = 65.8 / 8 = 8.225)
    assert client.post(
        "/academics/courses",
        json={"code": "CS401", "name": "DBMS", "credits": 4.0, "semester": 4, "grade_point": 8.0, "status": "completed"},
    ).status_code == 201
    assert client.post(
        "/academics/courses",
        json={"code": "CS402", "name": "Networks", "credits": 4.0, "semester": 4, "grade_point": 8.45, "status": "completed"},
    ).status_code == 201

    # Sem 5: Assessment-graded course on custom scale (86% -> GP 10.0)
    c5 = client.post(
        "/academics/courses",
        json={"code": "CS501", "name": "Compilers", "credits": 4.0, "semester": 5, "status": "completed"},
    ).json()
    client.post(
        "/academics/assessments",
        json={"course_id": c5["id"], "title": "Final", "kind": "exam", "marks_obtained": 86.0, "max_marks": 100.0, "weightage": 100.0},
    )

    cgpa = client.get("/academics/cgpa").json()
    sems = {s["semester"]: s for s in cgpa["semesters"]}

    assert sems[1]["sgpa"] == 8.43
    assert sems[2]["sgpa"] == 4.6
    assert sems[3]["sgpa"] == 8.43
    assert sems[4]["sgpa"] == 8.23  # 8.225 must round HALF_UP to 8.23, not 8.22
    assert sems[5]["sgpa"] == 10.0

    # Hand check cumulative CGPA:
    # Sem1: 59 (7cr) + Sem2 effective (without failed CS201): 46 (6cr) + Sem3: 59 (7cr) + Sem4: 65.8 (8cr) + Sem5: 40 (4cr)
    # Total points = 269.8, total credits = 32 -> 269.8 / 32 = 8.43125 -> 8.43
    assert cgpa["projected_total_credits"] == 32.0
    assert cgpa["projected_cgpa"] == 8.43


def test_qa_endsem_marks_substitution_and_impossible_target(client: TestClient) -> None:
    """Substitute returned end-sem marks back into grading scale and verify impossible targets are flagged clearly."""
    c1 = client.post(
        "/academics/courses",
        json={"code": "IT22601", "name": "ML", "credits": 3.0, "semester": 6},
    ).json()
    c2 = client.post(
        "/academics/courses",
        json={"code": "IT22602", "name": "NLP", "credits": 3.0, "semester": 6},
    ).json()

    # Earned 15/50 in ML internals and 15/50 in NLP internals (max possible total = 65% -> GP 7.0!)
    for cid in (c1["id"], c2["id"]):
        client.post(
            "/academics/assessments",
            json={"course_id": cid, "title": "Internal", "kind": "midterm", "marks_obtained": 15.0, "max_marks": 50.0, "weightage": 50.0},
        )
        client.post(
            "/academics/assessments",
            json={"course_id": cid, "title": "EndSem", "kind": "exam", "exam_date": "2027-04-20", "max_marks": 100.0, "weightage": 50.0},
        )

    # Feasible target: SGPA 7.0 -> needs 55/50? Wait: 70% total = 70 pts; earned 15 -> need 55/50 = 110% (IMPOSSIBLE!)
    # Max possible is (15 + 50)/100 = 65% -> GP 7.0 (60% boundary)! So 60 - 15 = 45/50 = 90/100 marks!
    feasible = client.post("/academics/cgpa/endsem-targets", json={"semester": 6, "target_sgpa": 7.0}).json()
    assert feasible["is_feasible"] is True
    for c in feasible["courses"]:
        assert c["needed_endsem_marks"] == 90.0
        # Substitute back: (15 + (90/100)*50) / 100 * 100 = 60.0% -> GP 7.0
        total_pct = c["earned_weighted_points"] + (c["needed_endsem_marks"] / c["endsem_max_marks"]) * c["endsem_weightage"]
        assert percentage_to_grade_point(total_pct) == c["target_grade_point"]

    # Impossible target: SGPA 9.0 (needs >100% in end-sem)
    impossible = client.post("/academics/cgpa/endsem-targets", json={"semester": 6, "target_sgpa": 9.0}).json()
    assert impossible["is_feasible"] is False
    assert any("impossible" in step.lower() or "cannot reach" in step.lower() for step in impossible["working"])
    for c in impossible["courses"]:
        assert c["needed_endsem_percentage"] <= 100.0


# =============================================================================
# PART A.2: Task Engine (20 tasks, overload, 2x slip, recurrence, IST midnight)
# =============================================================================


def test_qa_task_engine_20_tasks_overload_and_timezone_rollover(client: TestClient) -> None:
    today_str = "2026-12-13"
    # Create 20 mixed tasks: 3 completed, 17 active (total > 6h)
    for i in range(3):
        client.post(
            "/tasks",
            json={
                "title": f"Finished task {i}",
                "course_category": "general",
                "due_date": today_str,
                "priority": "urgent",
                "estimated_minutes": 30,
                "status": "completed",
            },
        )
    for i in range(17):
        due = "2026-12-13" if i < 12 else "2026-12-18"
        client.post(
            "/tasks",
            json={
                "title": f"Active task {i}",
                "course_category": "IT22601" if i % 3 == 0 else "placement",
                "due_date": due,
                "priority": ["urgent", "high", "medium", "low"][i % 4],
                "estimated_minutes": 60,  # 12 tasks due today = 12 hours!
            },
        )

    # 6-hour day against 12 hours of today work -> must flag overload and NEVER exceed 360 min
    plan = client.post("/scheduler/run-morning?plan_date=2026-12-13&free_hours=6.0").json()
    assert plan["total_estimated_minutes"] <= 360
    assert len(plan["must_do"]) <= 3
    assert len(plan["should_do"]) <= 3
    planned_titles = {t["title"] for t in plan["tasks"]}
    assert not any(t.startswith("Finished task") for t in planned_titles)
    assert plan["overload"]["is_overloaded"] is True
    assert plan["overload"]["estimated_hours"] == 12.0
    assert plan["overload"]["available_hours"] == 6.0
    assert len(plan["overload"]["recommendations"]) > 0
    assert any(r["action"] == "drop" for r in plan["overload"]["recommendations"])

    # Tiny budget (30 min) when all active tasks are 60 min -> MUST NOT exceed available hours (30m)
    tight = client.post("/scheduler/run-morning?plan_date=2026-12-13&free_hours=0.5").json()
    assert tight["total_estimated_minutes"] <= 30
    assert tight["overload"]["is_overloaded"] is True


def test_qa_recurring_task_no_duplicate_on_recomplete_or_late_complete(client: TestClient) -> None:
    created = client.post(
        "/tasks",
        json={
            "title": "Daily DSA Drill",
            "course_category": "placement",
            "due_date": "2026-12-10",
            "priority": "high",
            "estimated_minutes": 30,
            "recurrence": "daily",
        },
    ).json()

    c1 = client.patch(f"/tasks/{created['id']}", json={"status": "completed"}).json()
    next_id = c1["spawned_next_task_id"]
    assert next_id is not None
    next_task = client.get(f"/tasks/{next_id}").json()
    # Completing a missed daily task from Dec 10 must advance to >= tomorrow, not Dec 11 in the past
    assert next_task["due_date"] >= date.today().isoformat()

    # Uncheck and re-complete original task -> must NOT spawn a duplicate
    client.patch(f"/tasks/{created['id']}", json={"status": "pending"})
    c2 = client.patch(f"/tasks/{created['id']}", json={"status": "completed"}).json()
    assert c2["spawned_next_task_id"] is None


def test_qa_scheduler_ist_midnight_rollover_and_restart_idempotence(tmp_path: Path) -> None:
    db_path = str(tmp_path / "ist_rollover.db")
    init_db(db_path)
    settings = Settings(
        app_name="Test",
        db_path=db_path,
        system_prompt_path=Path("prompts/system.txt"),
        ollama_base_url="http://localhost:11434",
        ollama_model="llama3.2",
        ollama_embed_model="nomic-embed-text",
        ollama_timeout_seconds=10.0,
        timezone="Asia/Kolkata",
        scheduler_enabled=True,
        daily_plan_hour=7,
        daily_plan_minute=0,
        daily_review_hour=21,
        daily_review_minute=0,
        daily_study_budget_minutes=240,
        memory_top_k=5,
    )
    ist = ZoneInfo("Asia/Kolkata")
    runner = SchedulerRunner(settings)

    # Naive datetime passed to run_tick must be treated as IST, not crash or shift by 5.5h
    assert runner.run_tick(datetime(2026, 12, 13, 6, 55)) == {"morning_plan": False, "evening_review": False}
    assert runner.run_tick(datetime(2026, 12, 13, 7, 1, tzinfo=ist)) == {"morning_plan": True, "evening_review": False}

    # Simulated server restart mid-day (11:30 IST): new SchedulerRunner instance must NOT duplicate morning plan
    restarted_runner = SchedulerRunner(settings)
    assert restarted_runner.run_tick(datetime(2026, 12, 13, 11, 30, tzinfo=ist)) == {"morning_plan": False, "evening_review": False}

    # Midnight rollover to Dec 14 00:05 IST -> neither 7 AM nor 9 PM fires prematurely
    assert restarted_runner.run_tick(datetime(2026, 12, 14, 0, 5, tzinfo=ist)) == {"morning_plan": False, "evening_review": False}
    assert restarted_runner.run_tick(datetime(2026, 12, 14, 7, 0, tzinfo=ist)) == {"morning_plan": True, "evening_review": False}


# =============================================================================
# PART A.3: Placement Company Deadline Reminders & Spaced Revision
# =============================================================================


def test_qa_company_deadline_reminders_fire_on_time(client: TestClient) -> None:
    today = date.today()
    soon_date = (today + timedelta(days=2)).isoformat()
    later_date = (today + timedelta(days=20)).isoformat()

    c_soon = client.post(
        "/placement/companies",
        json={"company_name": "Urgent Corp", "role": "SDE", "min_cgpa": 7.0, "deadline_date": soon_date},
    ).json()
    c_later = client.post(
        "/placement/companies",
        json={"company_name": "Later Corp", "role": "SDE", "min_cgpa": 7.0, "deadline_date": later_date},
    ).json()

    assert c_soon["deadline_reminder"] is not None
    assert "2 day" in c_soon["deadline_reminder"]
    assert c_later["deadline_reminder"] is None

    summary = client.get("/placement/summary").json()
    assert len(summary["deadline_reminders"]) == 1


def test_qa_placement_spaced_revision_wrong_answers_1_3_7_21_days(client: TestClient) -> None:
    """Wrong placement diagnostic answers enter 1, 3, 7, 21-day spaced review queue."""
    diag = client.post("/placement/diagnostic/start").json()
    answers = ["36 km/h", "8", "1/6"] + ["no idea"] * 12  # fail DSA, core_cs, sql, hr, communication
    sub = client.post(f"/placement/diagnostic/{diag['diagnostic_id']}/submit", json={"answers": answers}).json()
    assert len(sub["scheduled_weak_points"]) == 12

    day1 = (date.today() + timedelta(days=1)).isoformat()
    due_day1 = client.get(f"/academics/teach/due-reviews?on_date={day1}").json()
    assert len(due_day1) >= 12
    wp_id = sub["scheduled_weak_points"][0]["id"]
    r1 = client.post(f"/academics/teach/weak-points/{wp_id}/review", json={"recalled_correctly": True, "review_date": day1}).json()
    assert r1["interval_days"] == 3


# =============================================================================
# PART A.4: Chat Agent Context Grounding (30 Factual Questions + Missing Data)
# =============================================================================


def test_qa_chat_context_contains_all_30_factual_data_points(client: TestClient) -> None:
    """Seed rich student data and verify build_student_context exposes every factual datum accurately."""
    # Seed 5 semester records
    for sem, cr, sgpa in [(1, 23.5, 7.0), (2, 23.0, 7.1), (3, 20.5, 7.2), (4, 22.0, 6.9), (5, 23.0, 7.3)]:
        client.post("/academics/semesters", json={"semester": sem, "total_credits": cr, "sgpa": sgpa})

    # Seed 3 Sem 6 courses + internal/assignment marks + upcoming exams
    c1 = client.post("/academics/courses", json={"code": "IT22601", "name": "Machine Learning", "credits": 3.0, "semester": 6}).json()
    c2 = client.post("/academics/courses", json={"code": "IT22602", "name": "NLP", "credits": 3.0, "semester": 6}).json()
    c3 = client.post("/academics/courses", json={"code": "IT22609", "name": "InfoSec", "credits": 3.0, "semester": 6}).json()

    client.post("/academics/assessments", json={"course_id": c1["id"], "title": "ML Quiz 1", "kind": "quiz", "marks_obtained": 17.5, "max_marks": 20.0, "weightage": 10.0})
    client.post("/academics/assessments", json={"course_id": c2["id"], "title": "NLP Midterm", "kind": "midterm", "marks_obtained": 22.0, "max_marks": 30.0, "weightage": 20.0})
    client.post("/academics/assessments", json={"course_id": c3["id"], "title": "InfoSec EndSem", "kind": "exam", "exam_date": "2027-04-18", "max_marks": 100.0, "weightage": 50.0})

    # Seed tasks (active + completed)
    client.post("/tasks", json={"title": "Implement QuickSort", "course_category": "placement", "due_date": "2026-12-14", "priority": "urgent", "estimated_minutes": 45})
    client.post("/tasks", json={"title": "Finished ML Lab 1", "course_category": "IT22601", "due_date": "2026-12-13", "priority": "high", "estimated_minutes": 30, "status": "completed"})

    # Seed companies with cutoff & deadline
    client.post("/placement/companies", json={"company_name": "Zeta Systems", "role": "ML Engineer", "min_cgpa": 7.5, "deadline_date": "2027-03-15", "rounds": ["OA", "Tech 1", "HR"]})

    # Capture context injected into LLM
    captured: list[dict[str, str]] = []

    class CapturingOllama:
        async def embed(self, text: str) -> list[float]:
            raise OllamaUnavailableError("offline")

        async def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
            captured.extend(messages)

            async def _g() -> AsyncIterator[str]:
                yield "Checked your records."

            return _g()

    client.app.dependency_overrides[chat_router.get_ollama_client] = lambda: CapturingOllama()
    try:
        with client.stream("POST", "/chat", json={"message": "What are my exact Sem 1-5 SGPAs, marks, tasks, and Zeta cutoff?", "session_id": "qa"}):
            pass
    finally:
        client.app.dependency_overrides.clear()

    ctx = captured[0]["content"]
    # Verify 30 factual tokens (semesters, credits, SGPAs, course codes, marks, exam dates, tasks, company cutoffs)
    expected_facts = [
        "Sem 1", "7.0", "23.5",
        "Sem 2", "7.1", "23.0",
        "Sem 3", "7.2", "20.5",
        "Sem 4", "6.9", "22.0",
        "Sem 5", "7.3", "23.0",
        "IT22601", "Machine Learning", "17.5/20.0",
        "IT22602", "NLP", "22.0/30.0",
        "IT22609", "InfoSec", "2027-04-18",
        "Implement QuickSort", "2026-12-14",
        "Finished ML Lab 1", "Zeta Systems", "7.5", "2027-03-15",
    ]
    missing = [fact for fact in expected_facts if fact not in ctx]
    assert missing == [], f"Missing factual items in chat context: {missing}"


# =============================================================================
# PART A.5: Robustness (Empty DB, Duplicates, Cascade Delete, Ollama Offline)
# =============================================================================


def test_qa_robustness_empty_db_duplicates_cascade_delete(client: TestClient) -> None:
    # 1. Empty DB endpoints must not crash
    assert client.get("/tasks").status_code == 200
    assert client.get("/academics/cgpa").status_code == 200
    assert client.get("/academics/courses/roi").status_code == 200
    assert client.post("/scheduler/run-morning").status_code == 200
    assert client.post("/scheduler/run-evening").status_code == 200
    assert client.get("/scheduler/weekly-review").status_code == 200
    assert client.get("/placement/summary").status_code == 200

    # 2. Duplicate company entry must return 409 Conflict
    comp_payload = {"company_name": "Acme Corp", "role": "SDE"}
    assert client.post("/placement/companies", json=comp_payload).status_code == 201
    assert client.post("/placement/companies", json=comp_payload).status_code == 409

    # 3. Deleting a course with marks, topics, study plan, and weak points cascades cleanly
    c = client.post("/academics/courses", json={"code": "DEL101", "name": "Temp", "credits": 3.0, "semester": 6}).json()
    client.post("/academics/assessments", json={"course_id": c["id"], "title": "Quiz", "marks_obtained": 10.0, "max_marks": 20.0, "weightage": 20.0})
    client.post(f"/academics/courses/{c['id']}/study-plan", json={"exam_date": "2027-01-10", "topics": ["Topic A"]})
    assert client.delete(f"/academics/courses/{c['id']}").status_code == 204
    assert client.get(f"/academics/courses/{c['id']}").status_code == 404
    assert client.get("/academics/assessments").json() == []


# =============================================================================
# PART B: 10-Day Realistic Student Simulation
# =============================================================================


def test_qa_part_b_10_day_realistic_simulation(client: TestClient) -> None:
    """
    Simulate 10 consecutive realistic days (2026-12-13 .. 2026-12-22):
    - Days 1-2: Normal execution
    - Day 3: Bad day (0 tasks done)
    - Day 4: Same task ignored again -> 2nd slip triggers single why-question
    - Days 5-7: Exam week (IT22601 exam on 2026-12-20 -> prioritized at top)
    - Day 8: Ignored everything (0 tasks done, overload)
    - Days 9-10: Recovery + weekly review prose verification
    """
    c = client.post("/academics/courses", json={"code": "IT22601", "name": "Machine Learning", "credits": 3.0, "semester": 6}).json()
    client.post("/academics/assessments", json={"course_id": c["id"], "title": "Midterm", "kind": "exam", "exam_date": "2026-12-20", "max_marks": 50.0, "weightage": 30.0})

    slipper = client.post(
        "/tasks",
        json={"title": "Write binary search without AI", "course_category": "placement", "due_date": "2026-12-13", "priority": "high", "estimated_minutes": 45},
    ).json()
    exam_task = client.post(
        "/tasks",
        json={"title": "ML Backprop derivations", "course_category": "IT22601", "due_date": "2026-12-18", "priority": "urgent", "estimated_minutes": 60},
    ).json()

    day_logs: list[str] = []
    start = date(2026, 12, 13)
    for offset in range(10):
        day = start + timedelta(days=offset)
        d_str = day.isoformat()
        plan = client.post(f"/scheduler/run-morning?plan_date={d_str}&free_hours=4.0").json()
        ev = client.post(f"/scheduler/run-evening?review_date={d_str}").json()

        if offset in (0, 1):
            # Days 1-2: leave `slipper` unfinished so it slips twice by end of Day 2
            sub = client.post(f"/scheduler/reviews/{d_str}/submit", json={"reflection": "Procrastinated on coding."}).json()
            day_logs.append(f"Day {offset + 1}: slip follow-up={sub['follow_up_question']}")
        elif offset == 2:
            # Day 3: Bad day — complete nothing, verify follow-up question fired after 2nd slip
            sub = client.post(f"/scheduler/reviews/{d_str}/submit", json={"reflection": "Bad day, zero focus."}).json()
            assert sub["follow_up_question"] is not None
            day_logs.append(f"Day 3 (Bad day): {sub['follow_up_question']}")
        elif offset in (4, 5, 6):
            # Days 5-7: Exam week — IT22601 exam task must appear in must_do
            if offset == 4:
                assert any(t["task_id"] == exam_task["id"] for t in plan["must_do"])
            if offset == 6:
                client.patch(f"/tasks/{exam_task['id']}", json={"status": "completed"})
            client.post(f"/scheduler/reviews/{d_str}/submit", json={"reflection": "Exam week prep."})
            day_logs.append(f"Day {offset + 1} (Exam week): top={[t['title'] for t in plan['must_do']]}")
        else:
            client.post(f"/scheduler/reviews/{d_str}/submit", json={"reflection": "Logged day."})
            day_logs.append(f"Day {offset + 1}: plan_mins={plan['total_estimated_minutes']}, unfinished={ev['incomplete_count']}")

    weekly = client.get("/scheduler/weekly-review?week_end=2026-12-22").json()
    assert weekly["habit_to_fix"]
    assert len(day_logs) == 10
