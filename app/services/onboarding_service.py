"""4-step resumable onboarding service that seeds courses, CGPA baseline, placement targets, and first-week plan."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, date, datetime, timedelta

from app.exceptions import ValidationDomainError
from app.schemas.academics import CourseCreate, SemesterRecordCreate
from app.schemas.auth import (
    OnboardingFinishResponse,
    OnboardingProgressRead,
    OnboardingStep1,
    OnboardingStep2,
    OnboardingStep3,
    OnboardingStep4,
)
from app.schemas.placement import CompanyTrackerCreate
from app.schemas.tasks import TaskCreate
from app.services import academics_service, auth_service, placement_service, scheduler_service, tasks_service


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _ensure_row(conn: sqlite3.Connection, user_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM onboarding_progress WHERE user_id = ?", (user_id,)).fetchone()
    if row is None:
        now = _utc_now_iso()
        conn.execute(
            "INSERT INTO onboarding_progress (user_id, current_step, updated_at) VALUES (?, 1, ?)",
            (user_id, now),
        )
        row = conn.execute("SELECT * FROM onboarding_progress WHERE user_id = ?", (user_id,)).fetchone()
    return row


def get_onboarding_progress(conn: sqlite3.Connection, user_id: int) -> OnboardingProgressRead:
    row = _ensure_row(conn, user_id)
    return OnboardingProgressRead(
        current_step=int(row["current_step"]),
        completed_steps=json.loads(row["completed_steps_json"]),
        step1=json.loads(row["step1_json"]),
        step2=json.loads(row["step2_json"]),
        step3=json.loads(row["step3_json"]),
        step4=json.loads(row["step4_json"]),
        is_completed=bool(row["is_completed"]),
        updated_at=str(row["updated_at"]),
    )


def save_step(conn: sqlite3.Connection, user_id: int, step: int, payload: object) -> OnboardingProgressRead:
    if step not in {1, 2, 3, 4}:
        raise ValidationDomainError("Onboarding step must be between 1 and 4.")

    row = _ensure_row(conn, user_id)
    completed: list[int] = json.loads(row["completed_steps_json"])
    if step not in completed:
        completed.append(step)
        completed.sort()

    now = _utc_now_iso()
    next_step = min(4, max(int(row["current_step"]), step + 1 if step < 4 else 4))

    if step == 1:
        assert isinstance(payload, OnboardingStep1)
        conn.execute(
            "UPDATE users SET name = ?, college = ?, year_of_study = ?, updated_at = ? WHERE id = ?",
            (payload.name.strip(), payload.college.strip(), payload.year_of_study.strip(), now, user_id),
        )
        conn.execute(
            "UPDATE onboarding_progress SET step1_json = ?, completed_steps_json = ?, current_step = ?, updated_at = ? WHERE user_id = ?",
            (payload.model_dump_json(), json.dumps(completed), next_step, now, user_id),
        )
    elif step == 2:
        assert isinstance(payload, OnboardingStep2)
        if payload.grading_scale:
            academics_service.update_grading_scale(conn, payload.grading_scale)
        existing_codes = {
            c.code for c in academics_service.list_courses(conn, semester=payload.semester)
        }
        for course in payload.courses:
            code = course.code.strip().upper()
            if code not in existing_codes:
                academics_service.create_course(
                    conn,
                    CourseCreate(
                        code=code,
                        name=course.name.strip(),
                        credits=course.credits,
                        semester=payload.semester,
                        status="ongoing",
                    ),
                )
        conn.execute(
            "UPDATE onboarding_progress SET step2_json = ?, completed_steps_json = ?, current_step = ?, updated_at = ? WHERE user_id = ?",
            (payload.model_dump_json(), json.dumps(completed), next_step, now, user_id),
        )
    elif step == 3:
        assert isinstance(payload, OnboardingStep3)
        conn.execute(
            "UPDATE users SET current_cgpa = ?, target_cgpa = ?, updated_at = ? WHERE id = ?",
            (payload.current_cgpa, payload.target_cgpa, now, user_id),
        )
        if not academics_service.list_semester_records(conn):
            academics_service.create_semester_record(
                conn,
                SemesterRecordCreate(
                    semester=1,
                    total_credits=payload.completed_credits,
                    sgpa=payload.current_cgpa,
                    status="completed",
                    notes="Prior baseline entered during onboarding",
                ),
            )
        conn.execute(
            "UPDATE onboarding_progress SET step3_json = ?, completed_steps_json = ?, current_step = ?, updated_at = ? WHERE user_id = ?",
            (payload.model_dump_json(), json.dumps(completed), next_step, now, user_id),
        )
    elif step == 4:
        assert isinstance(payload, OnboardingStep4)
        conn.execute(
            "UPDATE users SET weekly_free_hours = ?, best_study_time = ?, updated_at = ? WHERE id = ?",
            (payload.weekly_free_hours, payload.best_study_time, now, user_id),
        )
        existing_companies = {c.company_name.lower() for c in placement_service.list_companies(conn)}
        for comp_name in payload.target_companies:
            clean = comp_name.strip()
            if clean and clean.lower() not in existing_companies:
                placement_service.create_company(
                    conn,
                    CompanyTrackerCreate(
                        company_name=clean,
                        role=payload.target_role.strip(),
                        status="target",
                        notes=f"Target drive month: {payload.placement_month}",
                    ),
                )
        conn.execute(
            "UPDATE onboarding_progress SET step4_json = ?, completed_steps_json = ?, current_step = ?, updated_at = ? WHERE user_id = ?",
            (payload.model_dump_json(), json.dumps(completed), next_step, now, user_id),
        )

    return get_onboarding_progress(conn, user_id)


def finish_onboarding(conn: sqlite3.Connection, user_id: int) -> OnboardingFinishResponse:
    row = _ensure_row(conn, user_id)
    now = _utc_now_iso()
    step2 = json.loads(row["step2_json"])
    step4 = json.loads(row["step4_json"])

    weekly_hours = float(step4.get("weekly_free_hours") or 21.0)
    daily_free_hours = max(1.0, min(8.0, round(weekly_hours / 7.0, 1)))

    today = date.today()
    generated_count = 0

    existing_tasks = tasks_service.list_tasks(conn)
    if not existing_tasks:
        courses = step2.get("courses", [])
        for idx, c in enumerate(courses[:3]):
            tasks_service.create_task(
                conn,
                TaskCreate(
                    title=f"Outline Unit 1 syllabus & core definitions for {c['code']}",
                    course_category=str(c["code"]),
                    due_date=today + timedelta(days=idx),
                    priority="high",
                    estimated_minutes=45,
                ),
            )
            generated_count += 1

        tasks_service.create_task(
            conn,
            TaskCreate(
                title="Complete 15-question placement diagnostic without AI",
                course_category="placement",
                due_date=today,
                priority="urgent",
                estimated_minutes=45,
            ),
        )
        generated_count += 1

        tasks_service.create_task(
            conn,
            TaskCreate(
                title="Solve 2 core logic problems without autocomplete",
                course_category="placement",
                due_date=today + timedelta(days=1),
                priority="high",
                estimated_minutes=45,
                recurrence="daily",
            ),
        )
        generated_count += 1

    plan = scheduler_service.generate_daily_plan(
        conn,
        plan_date=today,
        free_hours=daily_free_hours,
    )

    conn.execute(
        "UPDATE onboarding_progress SET is_completed = 1, updated_at = ? WHERE user_id = ?",
        (now, user_id),
    )
    conn.execute(
        "UPDATE users SET onboarding_completed = 1, updated_at = ? WHERE id = ?",
        (now, user_id),
    )

    user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return OnboardingFinishResponse(
        user=auth_service.row_to_user(user_row),
        onboarding=get_onboarding_progress(conn, user_id),
        generated_tasks_count=generated_count,
        first_day_plan_summary=plan.summary_text,
    )
