"""Unit and integration tests for the 7 AM daily plan & 9 PM evening review scheduler."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import db_session, init_db
from app.schemas.scheduler import PlannedTaskItem
from app.services.scheduler_service import (
    SchedulerRunner,
    generate_daily_plan,
    generate_evening_review,
    score_task_for_plan,
    select_tasks_within_budget,
    should_run_evening_review,
    should_run_morning_plan,
    submit_evening_review,
)


def test_trigger_time_windows() -> None:
    tz = ZoneInfo("Asia/Kolkata")
    before_7am = datetime(2026, 12, 13, 6, 59, tzinfo=tz)
    at_7am = datetime(2026, 12, 13, 7, 0, tzinfo=tz)
    at_8am = datetime(2026, 12, 13, 8, 30, tzinfo=tz)
    before_9pm = datetime(2026, 12, 13, 20, 59, tzinfo=tz)
    at_9pm = datetime(2026, 12, 13, 21, 0, tzinfo=tz)

    assert should_run_morning_plan(before_7am, 7, 0, False) is False
    assert should_run_morning_plan(at_7am, 7, 0, False) is True
    assert should_run_morning_plan(at_8am, 7, 0, True) is False

    assert should_run_evening_review(before_9pm, 21, 0, False) is False
    assert should_run_evening_review(at_9pm, 21, 0, False) is True
    assert should_run_evening_review(at_9pm, 21, 0, True) is False


def test_score_task_prioritizes_overdue_due_today_and_exam_alignment() -> None:
    plan_day = date(2026, 12, 13)
    urgent_courses = {"IT22601"}

    overdue = {
        "priority": "medium",
        "status": "pending",
        "course_category": "general",
        "due_date": "2026-12-11",
    }
    due_today_general = {
        "priority": "medium",
        "status": "pending",
        "course_category": "general",
        "due_date": "2026-12-13",
    }
    due_today_exam = {
        "priority": "medium",
        "status": "pending",
        "course_category": "IT22601",
        "due_date": "2026-12-13",
    }
    future_low = {
        "priority": "low",
        "status": "pending",
        "course_category": "general",
        "due_date": "2026-12-25",
    }

    s_overdue, r_overdue, _, exp_overdue = score_task_for_plan(overdue, plan_day, urgent_courses)
    s_today_gen, _, _, _ = score_task_for_plan(due_today_general, plan_day, urgent_courses)
    s_today_exam, r_today, wt_today, exp_today = score_task_for_plan(due_today_exam, plan_day, urgent_courses)
    s_future, _, _, _ = score_task_for_plan(future_low, plan_day, urgent_courses)

    assert "overdue by 2 day(s)" in r_overdue
    assert "due today" in r_today
    assert "aligned with upcoming exam" in r_today
    assert wt_today == 25.0
    assert "\n" not in exp_overdue and "\n" not in exp_today
    assert "25% marks" in exp_today
    assert s_overdue > s_today_gen > s_future
    assert s_today_exam > s_today_gen


def test_select_tasks_within_budget() -> None:
    items = [
        PlannedTaskItem(
            task_id=1,
            title="Big task",
            course_category="general",
            priority="urgent",
            due_date=None,
            estimated_minutes=150,
            score=140.0,
            explanation="Deadline: overdue | Weightage: 0% marks | Effort: 150m.",
            reason="overdue",
        ),
        PlannedTaskItem(
            task_id=2,
            title="Medium task",
            course_category="dsa",
            priority="high",
            due_date=None,
            estimated_minutes=60,
            score=90.0,
            explanation="Deadline: due today | Weightage: 0% marks | Effort: 60m.",
            reason="due today",
        ),
        PlannedTaskItem(
            task_id=3,
            title="Too long",
            course_category="ml",
            priority="medium",
            due_date=None,
            estimated_minutes=120,
            score=80.0,
            explanation="Deadline: due this week | Weightage: 0% marks | Effort: 120m.",
            reason="this week",
        ),
        PlannedTaskItem(
            task_id=4,
            title="Quick review",
            course_category="nlp",
            priority="low",
            due_date=None,
            estimated_minutes=30,
            score=50.0,
            explanation="Deadline: no deadline | Weightage: 0% marks | Effort: 30m.",
            reason="low",
        ),
    ]

    selected = select_tasks_within_budget(items, budget_minutes=240)
    assert [t.task_id for t in selected] == [1, 2, 4]
    assert sum(t.estimated_minutes for t in selected) == 240

    # If budget is smaller than any task, keep top-1 so plan is never silently empty
    tiny_budget = select_tasks_within_budget(items, budget_minutes=30)
    # Task 4 fits (30m) in greedy pass, so let's test when ALL tasks exceed budget
    all_large = [items[0], items[2]]
    fallback = select_tasks_within_budget(all_large, budget_minutes=45)
    assert [t.task_id for t in fallback] == [1]


def test_morning_plan_evening_review_and_reschedule_flow(client: TestClient) -> None:
    # Seed course + upcoming exam + tasks
    c_resp = client.post(
        "/academics/courses",
        json={"code": "IT22602", "name": "NLP", "credits": 3.0, "semester": 6},
    )
    course_id = c_resp.json()["id"]
    client.post(
        "/academics/assessments",
        json={
            "course_id": course_id,
            "title": "Midterm",
            "exam_date": "2026-12-16",
            "max_marks": 50.0,
            "weightage": 25.0,
        },
    )

    t1 = client.post(
        "/tasks",
        json={
            "title": "Write array second-largest logic without AI",
            "course_category": "placement",
            "due_date": "2026-12-13",
            "priority": "urgent",
            "estimated_minutes": 45,
        },
    ).json()
    t2 = client.post(
        "/tasks",
        json={
            "title": "Revise tokenization notes",
            "course_category": "IT22602",
            "due_date": "2026-12-13",
            "priority": "high",
            "estimated_minutes": 60,
        },
    ).json()

    plan_resp = client.post("/scheduler/run-morning?plan_date=2026-12-13&budget_minutes=180")
    assert plan_resp.status_code == 200
    plan = plan_resp.json()
    assert len(plan["tasks"]) == 2
    assert len(plan["must_do"]) == 2
    assert len(plan["should_do"]) == 0
    assert len(plan["upcoming_exams"]) == 1
    assert "Start must-do #" in plan["first_action"]

    # Complete task 1, leave task 2 incomplete
    client.patch(f"/tasks/{t1['id']}", json={"status": "completed"})

    review_resp = client.post("/scheduler/run-evening?review_date=2026-12-13")
    assert review_resp.status_code == 200
    review = review_resp.json()
    assert review["completed_count"] == 1
    assert review["incomplete_count"] == 1
    assert review["incomplete_tasks"][0]["task_id"] == t2["id"]
    assert review["status"] == "pending_review"

    # Submit reflection and reschedule incomplete task to Dec 14
    submit_resp = client.post(
        "/scheduler/reviews/2026-12-13/submit",
        json={
            "reflection": "Spent too long debugging edge cases, moving NLP revision to tomorrow.",
            "reschedule_incomplete_to": "2026-12-14",
        },
    )
    assert submit_resp.status_code == 200
    assert submit_resp.json()["status"] == "reviewed"

    updated_t2 = client.get(f"/tasks/{t2['id']}").json()
    assert updated_t2["due_date"] == "2026-12-14"


def test_scheduler_runner_fires_once_per_day(tmp_path: Path) -> None:
    db_path = str(tmp_path / "runner.db")
    init_db(db_path)

    with db_session(db_path) as conn:
        conn.execute(
            """
            INSERT INTO tasks (title, course_category, due_date, priority, estimated_minutes, status, recurrence, notes, created_at, updated_at)
            VALUES ('Daily DSA', 'placement', '2026-12-13', 'high', 30, 'pending', 'daily', '', '2026-12-13T00:00:00Z', '2026-12-13T00:00:00Z')
            """
        )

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
    runner = SchedulerRunner(settings)
    tz = ZoneInfo("Asia/Kolkata")

    # 06:30 -> neither fires
    assert runner.run_tick(datetime(2026, 12, 13, 6, 30, tzinfo=tz)) == {
        "morning_plan": False,
        "evening_review": False,
    }
    # 07:05 -> morning fires once
    assert runner.run_tick(datetime(2026, 12, 13, 7, 5, tzinfo=tz)) == {
        "morning_plan": True,
        "evening_review": False,
    }
    # 07:10 -> does not re-fire
    assert runner.run_tick(datetime(2026, 12, 13, 7, 10, tzinfo=tz)) == {
        "morning_plan": False,
        "evening_review": False,
    }
    # 21:00 -> evening fires once
    assert runner.run_tick(datetime(2026, 12, 13, 21, 0, tzinfo=tz)) == {
        "morning_plan": False,
        "evening_review": True,
    }
    # 21:15 -> does not re-fire
    assert runner.run_tick(datetime(2026, 12, 13, 21, 15, tzinfo=tz)) == {
        "morning_plan": False,
        "evening_review": False,
    }


def test_morning_plan_caps_3_plus_3_and_ranks_by_deadline_weightage_effort(client: TestClient) -> None:
    c_resp = client.post(
        "/academics/courses",
        json={"code": "IT22601", "name": "Machine Learning", "credits": 3.0, "semester": 6},
    )
    course_id = c_resp.json()["id"]
    client.post(
        "/academics/assessments",
        json={
            "course_id": course_id,
            "title": "End Sem",
            "exam_date": "2026-12-17",
            "max_marks": 100.0,
            "weightage": 50.0,
        },
    )

    for idx in range(8):
        client.post(
            "/tasks",
            json={
                "title": f"Task {idx + 1}",
                "course_category": "IT22601" if idx == 0 else "general",
                "due_date": "2026-12-13",
                "priority": "high" if idx < 4 else "medium",
                "estimated_minutes": 20,
            },
        )

    resp = client.post("/scheduler/run-morning?plan_date=2026-12-13&free_hours=6.0")
    assert resp.status_code == 200
    plan = resp.json()
    assert len(plan["must_do"]) == 3
    assert len(plan["should_do"]) == 3
    assert len(plan["tasks"]) == 6
    assert plan["must_do"][0]["course_category"] == "IT22601"
    for item in plan["tasks"]:
        assert item["explanation"]
        assert "\n" not in item["explanation"]


def test_overload_detection_proposes_move_and_drop(client: TestClient) -> None:
    # 4 tasks totaling 300 minutes (5.0 hours) against 3.0 free hours
    for title, mins, prio, due in [
        ("ML Midterm Prep", 90, "urgent", "2026-12-13"),
        ("DSA Arrays", 90, "high", "2026-12-13"),
        ("NLP Notes", 60, "medium", "2026-12-13"),
        ("Optional cleanup", 60, "low", None),
    ]:
        client.post(
            "/tasks",
            json={
                "title": title,
                "course_category": "general",
                "due_date": due,
                "priority": prio,
                "estimated_minutes": mins,
            },
        )

    resp = client.post("/scheduler/run-morning?plan_date=2026-12-13&free_hours=3.0")
    assert resp.status_code == 200
    overload = resp.json()["overload"]
    assert overload["is_overloaded"] is True
    assert overload["available_hours"] == 3.0
    assert overload["estimated_hours"] == 5.0
    assert overload["excess_hours"] == 2.0
    actions = {r["title"]: r["action"] for r in overload["recommendations"]}
    assert actions["Optional cleanup"] == "drop"
    assert actions["NLP Notes"] == "move"


def test_evening_checkin_asks_why_after_second_slip(client: TestClient) -> None:
    task = client.post(
        "/tasks",
        json={
            "title": "Implement binary search without AI",
            "course_category": "placement",
            "due_date": "2026-12-13",
            "priority": "high",
            "estimated_minutes": 45,
        },
    ).json()

    # Day 1 evening check-in -> first slip (slip_count = 1, no 2x follow-up yet)
    r1 = client.post("/scheduler/run-evening?review_date=2026-12-13")
    assert r1.status_code == 200
    s1 = client.post(
        "/scheduler/reviews/2026-12-13/submit",
        json={"reflection": "Ran out of time today."},
    )
    assert s1.status_code == 200
    assert s1.json()["follow_up_question"] is None
    assert client.get(f"/tasks/{task['id']}").json()["slip_count"] == 1

    # Day 2 evening check-in -> second slip (slip_count = 2 -> triggers one why-question)
    r2 = client.post("/scheduler/run-evening?review_date=2026-12-14")
    assert r2.status_code == 200
    s2 = client.post(
        "/scheduler/reviews/2026-12-14/submit",
        json={"reflection": "Avoided coding again."},
    )
    assert s2.status_code == 200
    body2 = s2.json()
    assert body2["follow_up_question"] is not None
    assert "slipped 2 times" in body2["follow_up_question"]
    assert len(body2["repeated_slip_tasks"]) == 1


def test_weekly_review_summary(client: TestClient) -> None:
    t1 = client.post(
        "/tasks",
        json={
            "title": "ML Gradient Descent",
            "course_category": "IT22601",
            "due_date": "2026-12-10",
            "priority": "high",
            "estimated_minutes": 90,
            "status": "completed",
        },
    ).json()
    assert t1["status"] == "completed"

    client.post(
        "/tasks",
        json={
            "title": "NLP Tokenization",
            "course_category": "IT22602",
            "due_date": "2026-12-12",
            "priority": "medium",
            "estimated_minutes": 60,
            "status": "pending",
        },
    )

    resp = client.get("/scheduler/weekly-review?week_end=2026-12-13")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_tasks"] == 2
    assert data["completed_tasks"] == 1
    assert data["completion_rate_percent"] == 50.0
    assert data["total_minutes_spent"] == 90
    assert data["time_spent_per_subject"][0]["subject"] == "IT22601"
    assert data["habit_to_fix"]

