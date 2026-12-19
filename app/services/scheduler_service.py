"""Daily and weekly task engine: morning planner, overload detector, evening check-in, and weekly review."""

from __future__ import annotations

import asyncio
import contextlib
import json
import sqlite3
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.config import Settings
from app.db import db_session
from app.exceptions import NotFoundError
from app.schemas.scheduler import (
    DailyPlanRead,
    DailyReviewDayPoint,
    DailyReviewRead,
    IncompleteTaskItem,
    OverloadRecommendation,
    OverloadReport,
    PlannedTaskItem,
    StreakRead,
    SubjectTimeBreakdown,
    UpcomingExamItem,
    WeeklyReviewRead,
)

PRIORITY_WEIGHTS: dict[str, float] = {
    "urgent": 40.0,
    "high": 30.0,
    "medium": 15.0,
    "low": 5.0,
}

STATUS_WEIGHTS: dict[str, float] = {
    "missed": 20.0,
    "in_progress": 12.0,
    "pending": 0.0,
}

MAX_MUST_DO = 3
MAX_SHOULD_DO = 3


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def get_tz(timezone_name: str) -> tzinfo:
    """Resolve an IANA timezone name with a safe UTC fallback."""
    try:
        return ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        return UTC


def should_run_morning_plan(
    now: datetime,
    plan_hour: int,
    plan_minute: int,
    already_generated_today: bool,
) -> bool:
    """Return True if the morning plan job should run at `now`."""
    if already_generated_today:
        return False
    return (now.hour, now.minute) >= (plan_hour, plan_minute)


def should_run_evening_review(
    now: datetime,
    review_hour: int,
    review_minute: int,
    already_generated_today: bool,
) -> bool:
    """Return True if the evening check-in job should run at `now`."""
    if already_generated_today:
        return False
    return (now.hour, now.minute) >= (review_hour, review_minute)


def _effort_score(estimated_minutes: int) -> float:
    if estimated_minutes <= 30:
        return 15.0
    if estimated_minutes <= 60:
        return 10.0
    if estimated_minutes <= 120:
        return 4.0
    return 0.0


def _field(row: Mapping[str, object], key: str, default: object = None) -> object:
    keys = row.keys() if hasattr(row, "keys") else ()
    return row[key] if key in keys else default


def score_task_for_plan(
    task: Mapping[str, object],
    plan_date: date,
    course_exam_info: Mapping[str, tuple[int, float]] | set[str],
) -> tuple[float, str, float, str]:
    """
    Score a task by deadline, marks weightage, and effort.

    Returns (score, reason_tags, effective_marks_weightage, one_line_explanation).
    """
    # Support legacy callers passing a set[str] of urgent course codes
    if isinstance(course_exam_info, set):
        exam_map: dict[str, tuple[int, float]] = {code.upper(): (3, 25.0) for code in course_exam_info}
    else:
        exam_map = {k.upper(): v for k, v in course_exam_info.items()}

    priority = str(task["priority"])
    status = str(task["status"])
    course_cat = str(task["course_category"]).strip()
    est_minutes = int(_field(task, "estimated_minutes", 30) or 30)

    score = PRIORITY_WEIGHTS.get(priority, 10.0) + STATUS_WEIGHTS.get(status, 0.0)
    reasons: list[str] = [f"priority={priority}"]

    if status == "missed":
        reasons.append("previously missed")
    elif status == "in_progress":
        reasons.append("already in progress")

    # 1. Deadline component
    deadline_desc = "no deadline"
    raw_due = _field(task, "due_date")
    if raw_due:
        due = date.fromisoformat(str(raw_due)[:10])
        delta_days = (due - plan_date).days
        if delta_days < 0:
            overdue_days = abs(delta_days)
            score += 100.0 + min(overdue_days * 5.0, 50.0)
            deadline_desc = f"overdue by {overdue_days} day(s)"
            reasons.append(deadline_desc)
        elif delta_days == 0:
            score += 80.0
            deadline_desc = "due today"
            reasons.append(deadline_desc)
        elif delta_days <= 3:
            score += 50.0
            deadline_desc = f"due in {delta_days} day(s)"
            reasons.append(deadline_desc)
        elif delta_days <= 7:
            score += 25.0
            deadline_desc = f"due in {delta_days} day(s)"
            reasons.append(deadline_desc)
        else:
            score += 5.0
            deadline_desc = f"due in {delta_days} day(s)"

    # Exam deadline alignment + marks weightage component
    exam_match = exam_map.get(course_cat.upper())
    course_weightage = 0.0
    if exam_match is not None:
        exam_days, course_weightage = exam_match
        if exam_days <= 7:
            score += 20.0
            reasons.append("aligned with upcoming exam")
        elif exam_days <= 14:
            score += 10.0
            reasons.append("exam within 14 days")

    explicit_weightage = _field(task, "marks_weightage")
    effective_weightage = (
        float(explicit_weightage) if explicit_weightage is not None else float(course_weightage)
    )
    effective_weightage = min(max(effective_weightage, 0.0), 100.0)
    score += round(effective_weightage * 0.8, 2)

    # 3. Effort component
    score += _effort_score(est_minutes)

    weightage_desc = f"{effective_weightage:g}% marks" if effective_weightage > 0 else "0% marks"
    one_line = (
        f"Deadline: {deadline_desc} | Weightage: {weightage_desc} | "
        f"Effort: {est_minutes}m (priority={priority})."
    )
    return round(score, 2), ", ".join(reasons), round(effective_weightage, 2), one_line


def select_tasks_within_budget(
    scored_tasks: Sequence[PlannedTaskItem],
    budget_minutes: int,
) -> list[PlannedTaskItem]:
    """Select ranked tasks fitting within budget_minutes (always keeping top 1 if non-empty)."""
    ordered = sorted(
        scored_tasks,
        key=lambda t: (-t.score, t.estimated_minutes, t.task_id),
    )
    if not ordered:
        return []

    selected: list[PlannedTaskItem] = []
    remaining = budget_minutes
    for item in ordered:
        if item.estimated_minutes <= remaining:
            selected.append(item)
            remaining -= item.estimated_minutes

    if not selected:
        selected.append(ordered[0])
    return selected


def build_tiered_plan_and_overload(
    scored_tasks: Sequence[PlannedTaskItem],
    *,
    plan_date: date,
    available_minutes: int,
    task_statuses: Mapping[int, str],
) -> tuple[list[PlannedTaskItem], list[PlannedTaskItem], OverloadReport]:
    """
    Cap daily selection at 3 must-do and 3 should-do items and detect time overload.

    Overload compares active demand (tasks due on/before plan_date, missed, in-progress, or unscheduled)
    against available_minutes, and proposes concrete move/drop actions for overflow items.
    """
    ordered = sorted(scored_tasks, key=lambda t: (-t.score, t.estimated_minutes, t.task_id))
    max_items = MAX_MUST_DO + MAX_SHOULD_DO

    chosen: list[PlannedTaskItem] = []
    remaining = available_minutes
    for item in ordered:
        if len(chosen) >= max_items:
            break
        if item.estimated_minutes <= remaining:
            chosen.append(item)
            remaining -= item.estimated_minutes

    must_do: list[PlannedTaskItem] = []
    should_do: list[PlannedTaskItem] = []
    for idx, item in enumerate(chosen):
        tier = "must_do" if idx < MAX_MUST_DO else "should_do"
        tagged = item.model_copy(update={"tier": tier})
        if tier == "must_do":
            must_do.append(tagged)
        else:
            should_do.append(tagged)

    selected_ids = {t.task_id for t in chosen}
    demand_tasks = [
        t
        for t in ordered
        if (
            t.due_date is None
            or date.fromisoformat(t.due_date[:10]) <= plan_date
            or task_statuses.get(t.task_id) in {"missed", "in_progress"}
        )
    ]
    estimated_demand_minutes = sum(t.estimated_minutes for t in demand_tasks)
    selected_minutes = sum(t.estimated_minutes for t in chosen)
    effective_estimated_minutes = max(estimated_demand_minutes, selected_minutes)

    is_overloaded = effective_estimated_minutes > available_minutes
    available_hours = round(available_minutes / 60.0, 2)
    estimated_hours = round(effective_estimated_minutes / 60.0, 2)
    excess_hours = round(max(0.0, (effective_estimated_minutes - available_minutes) / 60.0), 2)

    recommendations: list[OverloadRecommendation] = []
    tomorrow_str = (plan_date + timedelta(days=1)).isoformat()

    if is_overloaded:
        overflow_candidates = [t for t in demand_tasks if t.task_id not in selected_ids]
        if not overflow_candidates and ordered:
            overflow_candidates = [ordered[0]]

        for item in overflow_candidates:
            deadline_str = item.due_date[:10] if item.due_date else None
            if item.priority == "low" and item.marks_weightage <= 0:
                recommendations.append(
                    OverloadRecommendation(
                        task_id=item.task_id,
                        title=item.title,
                        estimated_minutes=item.estimated_minutes,
                        action="drop",
                        suggested_date=None,
                        reason="Low priority with 0% marks weightage; drop or defer to backlog.",
                    )
                )
            else:
                past_deadline = bool(deadline_str and tomorrow_str > deadline_str)
                suggested = deadline_str if past_deadline else tomorrow_str
                due_note = (
                    f" (deadline is {deadline_str}—split into smaller blocks today rather than moving past deadline)"
                    if past_deadline
                    else ""
                )
                reason_text = (
                    f"Exceeds today's {available_hours}h budget; keep on {suggested}{due_note}."
                    if past_deadline
                    else f"Exceeds today's {available_hours}h budget; move to {suggested}."
                )
                recommendations.append(
                    OverloadRecommendation(
                        task_id=item.task_id,
                        title=item.title,
                        estimated_minutes=item.estimated_minutes,
                        action="move",
                        suggested_date=suggested,
                        reason=reason_text,
                    )
                )

        message = (
            f"Overload detected: {estimated_hours}h of due/active work exceeds your "
            f"{available_hours}h available today (+{excess_hours}h)."
        )
    else:
        message = (
            f"No overload: {estimated_hours}h estimated fits within {available_hours}h available today."
        )

    overload_report = OverloadReport(
        is_overloaded=is_overloaded,
        available_hours=available_hours,
        estimated_hours=estimated_hours,
        excess_hours=excess_hours,
        message=message,
        recommendations=recommendations,
    )
    return must_do, should_do, overload_report


def generate_daily_plan(
    conn: sqlite3.Connection,
    *,
    plan_date: date | None = None,
    budget_minutes: int | None = None,
    free_hours: float | None = None,
) -> DailyPlanRead:
    """Build and persist Today's Plan capped at 3 must-do + 3 should-do with overload detection."""
    target_date = plan_date or date.today()
    if free_hours is not None:
        effective_minutes = max(15, round(free_hours * 60))
        effective_hours = round(free_hours, 2)
    elif budget_minutes is not None:
        effective_minutes = budget_minutes
        effective_hours = round(budget_minutes / 60.0, 2)
    else:
        effective_minutes = 240
        effective_hours = 4.0

    horizon_end = (target_date + timedelta(days=90)).isoformat()

    exam_rows = conn.execute(
        """
        SELECT a.id AS assessment_id, a.title, a.exam_date, a.weightage,
               c.code AS course_code, c.name AS course_name
        FROM assessments a
        JOIN courses c ON c.id = a.course_id
        WHERE a.status = 'upcoming'
          AND a.exam_date IS NOT NULL
          AND a.exam_date >= ?
          AND a.exam_date <= ?
        ORDER BY a.exam_date ASC
        """,
        (target_date.isoformat(), horizon_end),
    ).fetchall()

    upcoming_exams: list[UpcomingExamItem] = []
    course_exam_info: dict[str, tuple[int, float]] = {}
    for row in exam_rows:
        exam_day = date.fromisoformat(str(row["exam_date"])[:10])
        days_rem = (exam_day - target_date).days
        weight = float(row["weightage"])
        if days_rem <= 14:
            for key in (str(row["course_code"]).strip().upper(), str(row["course_name"]).strip().upper()):
                prev = course_exam_info.get(key)
                if prev is None:
                    course_exam_info[key] = (days_rem, weight)
                else:
                    course_exam_info[key] = (min(prev[0], days_rem), min(100.0, prev[1] + weight))

        upcoming_exams.append(
            UpcomingExamItem(
                assessment_id=row["assessment_id"],
                course_code=row["course_code"],
                course_name=row["course_name"],
                title=row["title"],
                exam_date=row["exam_date"],
                days_remaining=days_rem,
                weightage=weight,
            )
        )

    task_rows = conn.execute(
        """
        SELECT id, title, course_category, due_date, priority, estimated_minutes, marks_weightage, status, slip_count
        FROM tasks
        WHERE status IN ('pending', 'in_progress', 'missed')
        """
    ).fetchall()

    scored: list[PlannedTaskItem] = []
    task_statuses: dict[int, str] = {}
    for row in task_rows:
        task_statuses[int(row["id"])] = str(row["status"])
        score, reason, eff_weight, explanation = score_task_for_plan(row, target_date, course_exam_info)
        scored.append(
            PlannedTaskItem(
                task_id=row["id"],
                title=row["title"],
                course_category=row["course_category"],
                priority=row["priority"],
                due_date=row["due_date"],
                estimated_minutes=row["estimated_minutes"],
                marks_weightage=eff_weight,
                score=score,
                status=str(row["status"]),
                slip_count=int(row["slip_count"] or 0),
                explanation=explanation,
                reason=reason,
            )
        )

    must_do, should_do, overload = build_tiered_plan_and_overload(
        scored,
        plan_date=target_date,
        available_minutes=effective_minutes,
        task_statuses=task_statuses,
    )
    chosen = [*must_do, *should_do]
    total_minutes = sum(t.estimated_minutes for t in chosen)

    weak_topic = conn.execute(
        """
        SELECT name, category, proficiency
        FROM placement_topics
        WHERE status != 'confident'
        ORDER BY proficiency ASC, id ASC
        LIMIT 1
        """
    ).fetchone()
    placement_focus: str | None = (
        f"Practice '{weak_topic['name']}' ({weak_topic['category']}, proficiency {weak_topic['proficiency']}%) without AI"
        if weak_topic
        else None
    )

    if must_do:
        top = must_do[0]
        first_action = (
            f"Start must-do #{top.task_id} '{top.title}' ({min(top.estimated_minutes, 10)}m kickoff "
            f"of {top.estimated_minutes}m planned)."
        )
        lines = [
            f"Today's Plan ({target_date.isoformat()}) - {total_minutes}/{effective_minutes} min ({effective_hours}h free):"
        ]
        lines.append("Must-do:")
        for idx, item in enumerate(must_do, start=1):
            lines.append(f"{idx}. [{item.course_category}] {item.title} ({item.estimated_minutes}m) - {item.explanation}")
        if should_do:
            lines.append("Should-do:")
            for idx, item in enumerate(should_do, start=1):
                lines.append(f"{idx}. [{item.course_category}] {item.title} ({item.estimated_minutes}m) - {item.explanation}")
    else:
        first_action = (
            f"{placement_focus} for 10 minutes right now."
            if placement_focus
            else "Nothing assigned yet. Tell iduppu azhagi in Chat what to assign for today."
        )
        lines = [
            (
                f"Today's Plan ({target_date.isoformat()}): No pending tasks. Focus: {placement_focus}."
                if placement_focus
                else f"Today's Plan ({target_date.isoformat()}): No tasks assigned yet. Ask iduppu azhagi in Chat to assign tasks, study, or placement practice."
            )
        ]

    if overload.is_overloaded:
        lines.append(overload.message)
        for rec in overload.recommendations[:3]:
            lines.append(f"- {rec.action.upper()} #{rec.task_id} '{rec.title}': {rec.reason}")

    if upcoming_exams:
        nearest = upcoming_exams[0]
        lines.append(
            f"Nearest exam: {nearest.course_code} {nearest.title} in {nearest.days_remaining} day(s) ({nearest.exam_date})."
        )
    lines.append(f"Next 10 minutes: {first_action}")
    summary_text = "\n".join(lines)

    now = _utc_now_iso()
    plan_blob = json.dumps(
        {
            "free_hours": effective_hours,
            "budget_minutes": effective_minutes,
            "must_do": [t.model_dump() for t in must_do],
            "should_do": [t.model_dump() for t in should_do],
            "tasks": [t.model_dump() for t in chosen],
            "upcoming_exams": [e.model_dump() for e in upcoming_exams],
            "overload": overload.model_dump(),
            "placement_focus": placement_focus,
            "first_action": first_action,
        }
    )

    conn.execute(
        """
        INSERT INTO daily_plans (plan_date, plan_json, summary_text, total_estimated_minutes, created_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(plan_date) DO UPDATE SET
            plan_json = excluded.plan_json,
            summary_text = excluded.summary_text,
            total_estimated_minutes = excluded.total_estimated_minutes,
            created_at = excluded.created_at
        """,
        (target_date.isoformat(), plan_blob, summary_text, total_minutes, now),
    )

    return DailyPlanRead(
        plan_date=target_date.isoformat(),
        free_hours=effective_hours,
        budget_minutes=effective_minutes,
        total_estimated_minutes=total_minutes,
        must_do=must_do,
        should_do=should_do,
        tasks=chosen,
        upcoming_exams=upcoming_exams,
        overload=overload,
        placement_focus=placement_focus,
        first_action=first_action,
        summary_text=summary_text,
        created_at=now,
    )


def _hydrate_live_task_states(
    conn: sqlite3.Connection, items: Sequence[PlannedTaskItem]
) -> list[PlannedTaskItem]:
    if not items:
        return []
    ids = tuple({item.task_id for item in items})
    placeholders = ",".join("?" for _ in ids)
    rows = conn.execute(
        f"SELECT id, status, slip_count FROM tasks WHERE id IN ({placeholders})",
        ids,
    ).fetchall()
    live_map = {int(r["id"]): (str(r["status"]), int(r["slip_count"] or 0)) for r in rows}
    hydrated: list[PlannedTaskItem] = []
    for item in items:
        state = live_map.get(item.task_id)
        if state is not None:
            hydrated.append(item.model_copy(update={"status": state[0], "slip_count": state[1]}))
        else:
            hydrated.append(item)
    return hydrated


def get_daily_plan(conn: sqlite3.Connection, plan_date: date) -> DailyPlanRead:
    row = conn.execute("SELECT * FROM daily_plans WHERE plan_date = ?", (plan_date.isoformat(),)).fetchone()
    if row is None:
        raise NotFoundError(f"No daily plan found for {plan_date.isoformat()}.")
    data = json.loads(row["plan_json"])
    tasks = _hydrate_live_task_states(conn, [PlannedTaskItem(**t) for t in data["tasks"]])
    must_do = _hydrate_live_task_states(
        conn, [PlannedTaskItem(**t) for t in data.get("must_do", [])]
    ) or [t for t in tasks if t.tier == "must_do"]
    should_do = _hydrate_live_task_states(
        conn, [PlannedTaskItem(**t) for t in data.get("should_do", [])]
    ) or [t for t in tasks if t.tier == "should_do"]
    overload_raw = data.get("overload") or {
        "is_overloaded": False,
        "available_hours": round(data["budget_minutes"] / 60.0, 2),
        "estimated_hours": round(row["total_estimated_minutes"] / 60.0, 2),
        "excess_hours": 0.0,
        "message": "No overload.",
        "recommendations": [],
    }
    return DailyPlanRead(
        plan_date=row["plan_date"],
        free_hours=data.get("free_hours", round(data["budget_minutes"] / 60.0, 2)),
        budget_minutes=data["budget_minutes"],
        total_estimated_minutes=row["total_estimated_minutes"],
        must_do=must_do,
        should_do=should_do,
        tasks=tasks,
        upcoming_exams=[UpcomingExamItem(**e) for e in data["upcoming_exams"]],
        overload=OverloadReport(**overload_raw),
        placement_focus=data.get("placement_focus"),
        first_action=data["first_action"],
        summary_text=row["summary_text"],
        created_at=row["created_at"],
    )


def _build_repeated_slip_question(repeated_tasks: Sequence[IncompleteTaskItem]) -> str | None:
    if not repeated_tasks:
        return None
    top = repeated_tasks[0]
    return (
        f"'{top.title}' (#{top.task_id}) has slipped {top.slip_count} times—"
        "what is actually stopping you from finishing it?"
    )


def generate_evening_review(
    conn: sqlite3.Connection,
    *,
    review_date: date | None = None,
) -> DailyReviewRead:
    """Build and persist the 9 PM check-in asking what got done and flagging repeated slips."""
    target_date = review_date or date.today()
    date_str = target_date.isoformat()

    planned_task_ids: set[int] = set()
    plan_row = conn.execute("SELECT plan_json FROM daily_plans WHERE plan_date = ?", (date_str,)).fetchone()
    if plan_row is not None:
        plan_data = json.loads(plan_row["plan_json"])
        planned_task_ids = {int(t["task_id"]) for t in plan_data.get("tasks", [])}

    completed_today_rows = conn.execute(
        """
        SELECT id FROM tasks
        WHERE status = 'completed' AND completed_at IS NOT NULL AND SUBSTR(completed_at, 1, 10) = ?
        """,
        (date_str,),
    ).fetchall()
    completed_ids = {int(r["id"]) for r in completed_today_rows}

    if planned_task_ids:
        placeholders = ",".join("?" for _ in planned_task_ids)
        planned_completed = conn.execute(
            f"SELECT id FROM tasks WHERE status = 'completed' AND id IN ({placeholders})",
            tuple(planned_task_ids),
        ).fetchall()
        completed_ids.update(int(r["id"]) for r in planned_completed)

    due_or_planned_incomplete = conn.execute(
        """
        SELECT id, title, course_category, priority, due_date, estimated_minutes, slip_count
        FROM tasks
        WHERE status IN ('pending', 'in_progress', 'missed')
          AND (due_date IS NOT NULL AND due_date <= ?)
        ORDER BY due_date ASC, id ASC
        """,
        (date_str,),
    ).fetchall()

    incomplete_map: dict[int, IncompleteTaskItem] = {}
    for row in due_or_planned_incomplete:
        incomplete_map[int(row["id"])] = IncompleteTaskItem(
            task_id=row["id"],
            title=row["title"],
            course_category=row["course_category"],
            priority=row["priority"],
            due_date=row["due_date"],
            estimated_minutes=row["estimated_minutes"],
            slip_count=int(row["slip_count"] or 0),
        )

    if planned_task_ids:
        placeholders = ",".join("?" for _ in planned_task_ids)
        planned_incomplete = conn.execute(
            f"""
            SELECT id, title, course_category, priority, due_date, estimated_minutes, slip_count
            FROM tasks
            WHERE status IN ('pending', 'in_progress', 'missed') AND id IN ({placeholders})
            """,
            tuple(planned_task_ids),
        ).fetchall()
        for row in planned_incomplete:
            incomplete_map[int(row["id"])] = IncompleteTaskItem(
                task_id=row["id"],
                title=row["title"],
                course_category=row["course_category"],
                priority=row["priority"],
                due_date=row["due_date"],
                estimated_minutes=row["estimated_minutes"],
                slip_count=int(row["slip_count"] or 0),
            )

    incomplete_tasks = list(incomplete_map.values())
    repeated_slip_tasks = [t for t in incomplete_tasks if t.slip_count >= 2]
    follow_up_question = _build_repeated_slip_question(repeated_slip_tasks)

    completed_count = len(completed_ids)
    incomplete_count = len(incomplete_tasks)

    if incomplete_tasks:
        names = ", ".join(f"#{t.task_id} {t.title}" for t in incomplete_tasks[:5])
        prompt_text = (
            f"Evening Check-in ({date_str}): What got done today? "
            f"Recorded {completed_count} completed and {incomplete_count} unfinished ({names}). "
            "Mark finished items or confirm moving the rest to tomorrow."
        )
        if follow_up_question:
            prompt_text += f" {follow_up_question}"
    else:
        prompt_text = (
            f"Evening Check-in ({date_str}): What got done today? "
            f"{completed_count} task(s) completed, 0 unfinished remaining."
        )

    now = _utc_now_iso()
    incomplete_json = json.dumps([t.model_dump() for t in incomplete_tasks])
    conn.execute(
        """
        INSERT INTO daily_reviews (
            review_date, completed_count, incomplete_count, prompt_text,
            incomplete_tasks_json, user_reflection, status, created_at, reviewed_at
        )
        VALUES (?, ?, ?, ?, ?, NULL, 'pending_review', ?, NULL)
        ON CONFLICT(review_date) DO UPDATE SET
            completed_count = excluded.completed_count,
            incomplete_count = excluded.incomplete_count,
            prompt_text = excluded.prompt_text,
            incomplete_tasks_json = excluded.incomplete_tasks_json,
            created_at = excluded.created_at
        """,
        (date_str, completed_count, incomplete_count, prompt_text, incomplete_json, now),
    )

    row = conn.execute("SELECT * FROM daily_reviews WHERE review_date = ?", (date_str,)).fetchone()
    return _row_to_review(row)


def _row_to_review(row: sqlite3.Row) -> DailyReviewRead:
    raw_items = json.loads(row["incomplete_tasks_json"])
    incomplete = [IncompleteTaskItem(**item) for item in raw_items]
    repeated = [item for item in incomplete if item.slip_count >= 2]
    return DailyReviewRead(
        review_date=row["review_date"],
        completed_count=row["completed_count"],
        incomplete_count=row["incomplete_count"],
        prompt_text=row["prompt_text"],
        follow_up_question=_build_repeated_slip_question(repeated),
        repeated_slip_tasks=repeated,
        incomplete_tasks=incomplete,
        user_reflection=row["user_reflection"],
        status=row["status"],
        created_at=row["created_at"],
        reviewed_at=row["reviewed_at"],
    )


def get_evening_review(conn: sqlite3.Connection, review_date: date) -> DailyReviewRead:
    row = conn.execute("SELECT * FROM daily_reviews WHERE review_date = ?", (review_date.isoformat(),)).fetchone()
    if row is None:
        raise NotFoundError(f"No evening review found for {review_date.isoformat()}.")
    return _row_to_review(row)


def list_pending_reviews(conn: sqlite3.Connection) -> list[DailyReviewRead]:
    rows = conn.execute(
        "SELECT * FROM daily_reviews WHERE status = 'pending_review' ORDER BY review_date DESC"
    ).fetchall()
    return [_row_to_review(r) for r in rows]


def submit_evening_review(
    conn: sqlite3.Connection,
    *,
    review_date: date,
    reflection: str,
    completed_task_ids: Sequence[int] = (),
    reschedule_to: date | None = None,
    auto_move_to_tomorrow: bool = True,
) -> DailyReviewRead:
    """Record what got done, move unfinished items (incrementing slip_count), and flag 2x slips."""
    date_str = review_date.isoformat()
    row = conn.execute("SELECT * FROM daily_reviews WHERE review_date = ?", (date_str,)).fetchone()
    if row is None:
        raise NotFoundError(f"No evening review found for {date_str}.")

    now = _utc_now_iso()
    done_set = {int(tid) for tid in completed_task_ids}
    if done_set:
        placeholders = ",".join("?" for _ in done_set)
        conn.execute(
            f"""
            UPDATE tasks
            SET status = 'completed', completed_at = ?, updated_at = ?
            WHERE id IN ({placeholders}) AND status != 'completed'
            """,
            (now, now, *done_set),
        )

    incomplete = [IncompleteTaskItem(**item) for item in json.loads(row["incomplete_tasks_json"])]
    remaining_items = [item for item in incomplete if item.task_id not in done_set]
    target_move_date = reschedule_to or (
        review_date + timedelta(days=1) if auto_move_to_tomorrow else None
    )

    updated_incomplete: list[IncompleteTaskItem] = []
    if remaining_items:
        ids = [item.task_id for item in remaining_items]
        placeholders = ",".join("?" for _ in ids)
        if target_move_date is not None:
            conn.execute(
                f"""
                UPDATE tasks
                SET carried_over_from = COALESCE(carried_over_from, due_date, ?),
                    due_date = ?, status = 'pending', slip_count = slip_count + 1,
                    carried_over = 1, last_slipped_at = ?, updated_at = ?
                WHERE id IN ({placeholders}) AND status IN ('pending', 'in_progress', 'missed')
                """,
                (date_str, target_move_date.isoformat(), now, now, *ids),
            )

        refreshed = conn.execute(
            f"""
            SELECT id, title, course_category, priority, due_date, estimated_minutes, slip_count
            FROM tasks
            WHERE id IN ({placeholders})
            """,
            tuple(ids),
        ).fetchall()
        for r in refreshed:
            updated_incomplete.append(
                IncompleteTaskItem(
                    task_id=r["id"],
                    title=r["title"],
                    course_category=r["course_category"],
                    priority=r["priority"],
                    due_date=r["due_date"],
                    estimated_minutes=r["estimated_minutes"],
                    slip_count=int(r["slip_count"] or 0),
                )
            )

    new_completed_count = int(row["completed_count"]) + len(done_set)
    new_incomplete_count = len(updated_incomplete)
    repeated = [item for item in updated_incomplete if item.slip_count >= 2]
    follow_up = _build_repeated_slip_question(repeated)

    prompt_text = row["prompt_text"]
    if follow_up and follow_up not in prompt_text:
        prompt_text = f"{prompt_text} Follow-up: {follow_up}"

    conn.execute(
        """
        UPDATE daily_reviews
        SET completed_count = ?, incomplete_count = ?, prompt_text = ?,
            incomplete_tasks_json = ?, user_reflection = ?, status = 'reviewed', reviewed_at = ?
        WHERE review_date = ?
        """,
        (
            new_completed_count,
            new_incomplete_count,
            prompt_text,
            json.dumps([t.model_dump() for t in updated_incomplete]),
            reflection.strip(),
            now,
            date_str,
        ),
    )

    updated = conn.execute("SELECT * FROM daily_reviews WHERE review_date = ?", (date_str,)).fetchone()
    return _row_to_review(updated)


def generate_weekly_review(
    conn: sqlite3.Connection,
    *,
    week_end: date | None = None,
) -> WeeklyReviewRead:
    """Compute 7-day completion rate, time spent per subject, and the one habit to fix next week."""
    end_date = week_end or date.today()
    start_date = end_date - timedelta(days=6)
    start_str = start_date.isoformat()
    end_str = end_date.isoformat()

    week_tasks = conn.execute(
        """
        SELECT id, title, course_category, due_date, estimated_minutes, status, slip_count, completed_at, last_slipped_at
        FROM tasks
        WHERE status != 'cancelled'
          AND (
              (due_date IS NOT NULL AND due_date >= ? AND due_date <= ?)
              OR (completed_at IS NOT NULL AND SUBSTR(completed_at, 1, 10) >= ? AND SUBSTR(completed_at, 1, 10) <= ?)
              OR (last_slipped_at IS NOT NULL AND SUBSTR(last_slipped_at, 1, 10) >= ? AND SUBSTR(last_slipped_at, 1, 10) <= ?)
          )
        """,
        (start_str, end_str, start_str, end_str, start_str, end_str),
    ).fetchall()

    total_tasks = len(week_tasks)
    completed_rows = [
        r
        for r in week_tasks
        if r["status"] == "completed"
        and r["completed_at"] is not None
        and start_str <= str(r["completed_at"])[:10] <= end_str
    ]
    # Also count tasks due this week that are marked completed even without completed_at timestamp
    completed_ids = {int(r["id"]) for r in completed_rows}
    for r in week_tasks:
        if r["status"] == "completed" and int(r["id"]) not in completed_ids:
            completed_rows.append(r)
            completed_ids.add(int(r["id"]))

    completed_count = len(completed_rows)
    completion_rate = round((completed_count / total_tasks) * 100.0, 1) if total_tasks > 0 else 0.0

    subject_minutes: dict[str, int] = defaultdict(int)
    subject_counts: dict[str, int] = defaultdict(int)
    for r in completed_rows:
        subj = str(r["course_category"]).strip() or "general"
        subject_minutes[subj] += int(r["estimated_minutes"])
        subject_counts[subj] += 1

    practice_rows = conn.execute(
        """
        SELECT minutes_spent, solved_without_ai
        FROM practice_logs
        WHERE SUBSTR(logged_at, 1, 10) >= ? AND SUBSTR(logged_at, 1, 10) <= ?
        """,
        (start_str, end_str),
    ).fetchall()
    for pr in practice_rows:
        subject_minutes["placement"] += int(pr["minutes_spent"])

    breakdown = [
        SubjectTimeBreakdown(
            subject=subj,
            completed_tasks=subject_counts[subj],
            minutes=mins,
            hours=round(mins / 60.0, 2),
        )
        for subj, mins in sorted(subject_minutes.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    total_minutes_spent = sum(item.minutes for item in breakdown)

    # Identify the single highest-priority habit to fix next week from concrete evidence
    repeated_slips = conn.execute(
        """
        SELECT title, slip_count
        FROM tasks
        WHERE slip_count >= 2 AND status != 'cancelled'
        ORDER BY slip_count DESC, id DESC
        LIMIT 1
        """
    ).fetchone()

    upcoming_exam = conn.execute(
        """
        SELECT c.code, a.title, a.exam_date
        FROM assessments a
        JOIN courses c ON c.id = a.course_id
        WHERE a.status = 'upcoming' AND a.exam_date IS NOT NULL
          AND a.exam_date >= ? AND a.exam_date <= ?
        ORDER BY a.exam_date ASC
        LIMIT 1
        """,
        (end_str, (end_date + timedelta(days=14)).isoformat()),
    ).fetchone()

    if repeated_slips is not None:
        habit_to_fix = (
            f"Stop postponing repeated tasks—break '{repeated_slips['title']}' into a 10-minute start tomorrow morning."
        )
        evidence = f"'{repeated_slips['title']}' has slipped {repeated_slips['slip_count']} times."
    elif total_tasks > 0 and completion_rate < 60.0:
        habit_to_fix = (
            "Stop over-committing your daily list—finish must-do #1 before starting anything else."
        )
        evidence = f"Weekly completion rate was {completion_rate}% ({completed_count}/{total_tasks} tasks)."
    elif practice_rows and sum(int(p["solved_without_ai"]) for p in practice_rows) == 0:
        habit_to_fix = "Solve at least one coding problem per day with AI autocomplete turned off."
        evidence = f"{len(practice_rows)} placement practice session(s) logged this week, 0 solved without AI."
    elif upcoming_exam is not None and subject_minutes.get(str(upcoming_exam["code"]), 0) == 0:
        days_left = (date.fromisoformat(str(upcoming_exam["exam_date"])[:10]) - end_date).days
        habit_to_fix = (
            f"Schedule a daily 30-minute block for {upcoming_exam['code']} before its upcoming exam."
        )
        evidence = (
            f"0 minutes completed for {upcoming_exam['code']} while '{upcoming_exam['title']}' "
            f"is {days_left} day(s) away."
        )
    else:
        habit_to_fix = "Lock a 30-minute morning block for your weakest placement topic before checking messages."
        evidence = (
            f"Completed {completed_count}/{total_tasks} tasks ({completion_rate}%) across {total_minutes_spent}m."
        )

    summary_lines = [
        f"Weekly Review ({start_str} to {end_str}):",
        f"- Completion rate: {completion_rate}% ({completed_count}/{total_tasks} tasks)",
        f"- Total focused time: {total_minutes_spent}m ({round(total_minutes_spent / 60.0, 2)}h)",
        "- Time per subject: "
        + (", ".join(f"{b.subject}={b.minutes}m" for b in breakdown) if breakdown else "none recorded"),
        f"- One habit to fix next week: {habit_to_fix} (Evidence: {evidence})",
    ]

    day_counts: dict[str, int] = defaultdict(int)
    day_minutes: dict[str, int] = defaultdict(int)
    for r in completed_rows:
        day_key = (
            str(r["completed_at"])[:10]
            if r["completed_at"] is not None
            else (str(r["due_date"])[:10] if r["due_date"] is not None else end_str)
        )
        if start_str <= day_key <= end_str:
            day_counts[day_key] += 1
            day_minutes[day_key] += int(r["estimated_minutes"])

    daily_breakdown = []
    for offset in range(7):
        day_obj = start_date + timedelta(days=offset)
        day_iso = day_obj.isoformat()
        daily_breakdown.append(
            DailyReviewDayPoint(
                date=day_iso,
                label=day_obj.strftime("%a"),
                completed_count=day_counts.get(day_iso, 0),
                minutes=day_minutes.get(day_iso, 0),
            )
        )

    return WeeklyReviewRead(
        week_start=start_str,
        week_end=end_str,
        total_tasks=total_tasks,
        completed_tasks=completed_count,
        completion_rate_percent=completion_rate,
        total_minutes_spent=total_minutes_spent,
        time_spent_per_subject=breakdown,
        daily_breakdown=daily_breakdown,
        habit_to_fix=habit_to_fix,
        evidence=evidence,
        summary_text="\n".join(summary_lines),
    )


def get_study_streak(
    conn: sqlite3.Connection,
    *,
    reference_date: date | None = None,
    timezone_name: str = "Asia/Kolkata",
) -> StreakRead:
    """Compute consecutive active IST days (completed tasks or reviewed days) ending today or yesterday."""
    tz = get_tz(timezone_name)
    ref = reference_date or datetime.now(tz).date()

    active_dates: set[date] = set()
    completed_today = 0
    week_start = ref - timedelta(days=6)
    completed_this_week = 0

    task_rows = conn.execute(
        "SELECT completed_at FROM tasks WHERE status = 'completed' AND completed_at IS NOT NULL"
    ).fetchall()
    for r in task_rows:
        raw_ts = str(r["completed_at"])
        try:
            dt = datetime.fromisoformat(raw_ts)
            local_day = dt.astimezone(tz).date() if dt.tzinfo else dt.date()
        except ValueError:
            local_day = date.fromisoformat(raw_ts[:10])
        active_dates.add(local_day)
        if local_day == ref:
            completed_today += 1
        if week_start <= local_day <= ref:
            completed_this_week += 1

    review_rows = conn.execute(
        "SELECT review_date FROM daily_reviews WHERE status = 'reviewed'"
    ).fetchall()
    for r in review_rows:
        with contextlib.suppress(ValueError):
            active_dates.add(date.fromisoformat(str(r["review_date"])[:10]))

    cursor = ref if ref in active_dates else (ref - timedelta(days=1))
    current_streak = 0
    while cursor in active_dates:
        current_streak += 1
        cursor -= timedelta(days=1)

    longest_streak = 0
    if active_dates:
        sorted_days = sorted(active_dates)
        run = 1
        longest_streak = 1
        for idx in range(1, len(sorted_days)):
            if (sorted_days[idx] - sorted_days[idx - 1]).days == 1:
                run += 1
                longest_streak = max(longest_streak, run)
            else:
                run = 1

    return StreakRead(
        current_streak_days=current_streak,
        longest_streak_days=max(longest_streak, current_streak),
        completed_today=completed_today,
        completed_this_week=completed_this_week,
    )


def ensure_daily_rollover(conn: sqlite3.Connection, *, current_date: date) -> dict[str, int]:
    """
    Idempotent IST midnight rollover check.

    Deduplicates any duplicate active recurring tasks without dropping unfinished work,
    and carries forward any unfinished prior-day tasks onto today's list marked `carried_over`.
    """
    today_iso = current_date.isoformat()
    now_iso = _utc_now_iso()

    dup_rows = conn.execute(
        """
        SELECT MIN(id) AS keep_id, title, course_category, recurrence, COALESCE(due_date, '') AS dd, COUNT(*) AS cnt
        FROM tasks
        WHERE recurrence != 'none' AND status IN ('pending', 'in_progress', 'missed')
        GROUP BY title, course_category, recurrence, COALESCE(due_date, '')
        HAVING cnt > 1
        """
    ).fetchall()
    removed = 0
    for row in dup_rows:
        cur = conn.execute(
            """
            DELETE FROM tasks
            WHERE id != ?
              AND title = ?
              AND course_category = ?
              AND recurrence = ?
              AND COALESCE(due_date, '') = ?
              AND status IN ('pending', 'in_progress', 'missed')
            """,
            (row["keep_id"], row["title"], row["course_category"], row["recurrence"], row["dd"]),
        )
        removed += cur.rowcount

    # Automatically roll over unfinished prior-day tasks to today and mark carried over
    to_carry = conn.execute(
        """
        SELECT id, title, due_date
        FROM tasks
        WHERE due_date IS NOT NULL
          AND due_date < ?
          AND status IN ('pending', 'in_progress', 'missed')
        ORDER BY due_date ASC, id ASC
        """,
        (today_iso,),
    ).fetchall()

    carried_titles: list[str] = []
    if to_carry:
        carried_titles = [str(r["title"]) for r in to_carry]
        conn.execute(
            """
            UPDATE tasks
            SET carried_over_from = COALESCE(carried_over_from, due_date),
                due_date = ?,
                status = 'pending',
                carried_over = 1,
                slip_count = slip_count + 1,
                last_slipped_at = ?,
                updated_at = ?
            WHERE due_date IS NOT NULL
              AND due_date < ?
              AND status IN ('pending', 'in_progress', 'missed')
            """,
            (today_iso, now_iso, now_iso, today_iso),
        )
        user_rows = conn.execute("SELECT id FROM users").fetchall()
        preview = ", ".join(carried_titles[:5])
        if len(carried_titles) > 5:
            preview += f", and {len(carried_titles) - 5} more"
        for u in user_rows:
            uid = int(u["id"])
            dedupe_key = f"{uid}:carry_over:{today_iso}"
            conn.execute(
                """
                INSERT OR IGNORE INTO notification_deliveries
                    (user_id, notification_type, dedupe_key, title, body, status, action_url, payload_json, created_at)
                VALUES (?, 'carry_over', ?, ?, ?, 'in_app_only', '/today', ?, ?)
                """,
                (
                    uid,
                    dedupe_key,
                    f"Carried over {len(carried_titles)} item(s) to today",
                    preview,
                    json.dumps({"titles": carried_titles[:10], "count": len(carried_titles)}),
                    now_iso,
                ),
            )

    active_count = conn.execute(
        "SELECT COUNT(*) FROM tasks WHERE status IN ('pending', 'in_progress', 'missed')"
    ).fetchone()[0]
    overdue_count = conn.execute(
        "SELECT COUNT(*) FROM tasks WHERE status IN ('pending', 'in_progress', 'missed') AND due_date < ?",
        (today_iso,),
    ).fetchone()[0]
    return {
        "active_tasks": int(active_count),
        "overdue_tasks": int(overdue_count),
        "duplicates_cleaned": int(removed),
        "carried_over_count": len(carried_titles),
    }


class SchedulerRunner:
    """Asyncio background loop firing the 7 AM plan and 9 PM review once per day."""

    def __init__(self, settings: Settings, *, poll_interval_seconds: float = 30.0) -> None:
        self.settings = settings
        self.poll_interval_seconds = poll_interval_seconds
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()

    def run_tick(self, now: datetime | None = None) -> dict[str, bool]:
        """Run a single schedule check tick (returns flags indicating which jobs fired)."""
        tz = get_tz(self.settings.timezone)
        if now is None:
            current = datetime.now(tz)
        elif now.tzinfo is None:
            current = now.replace(tzinfo=tz)
        else:
            current = now.astimezone(tz)
        today_str = current.date().isoformat()
        fired = {"morning_plan": False, "evening_review": False}

        with db_session(self.settings.db_path) as conn:
            ensure_daily_rollover(conn, current_date=current.date())
            has_plan = (
                conn.execute("SELECT 1 FROM daily_plans WHERE plan_date = ?", (today_str,)).fetchone()
                is not None
            )
            if should_run_morning_plan(
                current, self.settings.daily_plan_hour, self.settings.daily_plan_minute, has_plan
            ):
                generate_daily_plan(
                    conn,
                    plan_date=current.date(),
                    budget_minutes=self.settings.daily_study_budget_minutes,
                )
                fired["morning_plan"] = True

            has_review = (
                conn.execute("SELECT 1 FROM daily_reviews WHERE review_date = ?", (today_str,)).fetchone()
                is not None
            )
            if should_run_evening_review(
                current, self.settings.daily_review_hour, self.settings.daily_review_minute, has_review
            ):
                generate_evening_review(conn, review_date=current.date())
                fired["evening_review"] = True

            from app.services import notification_service

            notification_service.dispatch_due_notifications(
                conn, now_local=current, settings=self.settings
            )

        return fired

    async def _loop(self) -> None:
        while not self._stop_event.is_set():
            with contextlib.suppress(Exception):
                self.run_tick()
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.poll_interval_seconds)
            except TimeoutError:
                continue

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._loop(), name="sensei-daily-scheduler")

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
