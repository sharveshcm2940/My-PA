"""Task CRUD and recurrence scheduling helpers."""

from __future__ import annotations

import calendar
import sqlite3
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.exceptions import MissingTimeEstimateError, NotFoundError
from app.schemas.tasks import TaskCreate, TaskRead, TaskRecurrence, TaskUpdate, TodayChecklistRead


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _today_ist() -> date:
    try:
        return datetime.now(ZoneInfo("Asia/Kolkata")).date()
    except ZoneInfoNotFoundError:
        return datetime.now(UTC).date()


def advance_due_date(
    due_date_str: str | None,
    recurrence: TaskRecurrence,
    *,
    reference_date: date | None = None,
    clamp_to_future: bool = False,
) -> str | None:
    """Compute the next due date string for a recurring task."""
    if recurrence == "none":
        return due_date_str

    ref = reference_date or _today_ist()
    parsed = date.fromisoformat(due_date_str) if due_date_str else ref
    base = max(parsed, ref) if (clamp_to_future and parsed < ref) else parsed
    if recurrence == "daily":
        return (base + timedelta(days=1)).isoformat()
    if recurrence == "weekly":
        return (base + timedelta(days=7)).isoformat()
    if recurrence == "monthly":
        year = base.year + (base.month // 12)
        month = (base.month % 12) + 1
        last_day = calendar.monthrange(year, month)[1]
        return date(year, month, min(base.day, last_day)).isoformat()
    return due_date_str


def _row_to_task(row: sqlite3.Row, spawned_next_task_id: int | None = None) -> TaskRead:
    keys = row.keys()
    return TaskRead(
        id=row["id"],
        title=row["title"],
        course_category=row["course_category"],
        due_date=row["due_date"],
        priority=row["priority"],
        estimated_minutes=row["estimated_minutes"],
        marks_weightage=row["marks_weightage"] if "marks_weightage" in keys else None,
        status=row["status"],
        recurrence=row["recurrence"],
        notes=row["notes"],
        slip_count=row["slip_count"] if "slip_count" in keys else 0,
        last_slipped_at=row["last_slipped_at"] if "last_slipped_at" in keys else None,
        carried_over=bool(row["carried_over"]) if "carried_over" in keys and row["carried_over"] is not None else False,
        carried_over_from=row["carried_over_from"] if "carried_over_from" in keys else None,
        checkin_reason=str(row["checkin_reason"] or "") if "checkin_reason" in keys else "",
        completed_at=row["completed_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        spawned_next_task_id=spawned_next_task_id,
    )


def create_task(conn: sqlite3.Connection, payload: TaskCreate) -> TaskRead:
    title = payload.title.strip()
    if payload.estimated_minutes is None:
        raise MissingTimeEstimateError(title)

    now = _utc_now_iso()
    completed_at = now if payload.status == "completed" else None
    slip_count = 1 if payload.status == "missed" else 0
    last_slipped_at = now if payload.status == "missed" else None
    cursor = conn.execute(
        """
        INSERT INTO tasks (
            title, course_category, due_date, priority, estimated_minutes, marks_weightage,
            status, recurrence, notes, slip_count, last_slipped_at, completed_at, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            title,
            payload.course_category.strip(),
            payload.due_date.isoformat() if payload.due_date else None,
            payload.priority,
            payload.estimated_minutes,
            payload.marks_weightage,
            payload.status,
            payload.recurrence,
            payload.notes.strip(),
            slip_count,
            last_slipped_at,
            completed_at,
            now,
            now,
        ),
    )
    row = conn.execute("SELECT * FROM tasks WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return _row_to_task(row)


def list_tasks(
    conn: sqlite3.Connection,
    *,
    status: str | None = None,
    course_category: str | None = None,
    priority: str | None = None,
    due_before: date | None = None,
) -> list[TaskRead]:
    clauses: list[str] = []
    params: list[object] = []

    if status is not None:
        clauses.append("status = ?")
        params.append(status)
    if course_category is not None:
        clauses.append("LOWER(course_category) = LOWER(?)")
        params.append(course_category.strip())
    if priority is not None:
        clauses.append("priority = ?")
        params.append(priority)
    if due_before is not None:
        clauses.append("due_date IS NOT NULL AND due_date <= ?")
        params.append(due_before.isoformat())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"""
        SELECT * FROM tasks
        {where_sql}
        ORDER BY
            CASE status
                WHEN 'in_progress' THEN 0
                WHEN 'pending' THEN 1
                WHEN 'missed' THEN 2
                WHEN 'completed' THEN 3
                ELSE 4
            END,
            CASE WHEN due_date IS NULL THEN 1 ELSE 0 END,
            due_date ASC,
            CASE priority
                WHEN 'urgent' THEN 0
                WHEN 'high' THEN 1
                WHEN 'medium' THEN 2
                ELSE 3
            END,
            id DESC
        """,
        params,
    ).fetchall()
    return [_row_to_task(row) for row in rows]


def get_task(conn: sqlite3.Connection, task_id: int) -> TaskRead:
    row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"Task {task_id} not found.")
    return _row_to_task(row)


def update_task(conn: sqlite3.Connection, task_id: int, payload: TaskUpdate) -> TaskRead:
    existing = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if existing is None:
        raise NotFoundError(f"Task {task_id} not found.")

    fields = payload.model_dump(exclude_unset=True)
    if not fields:
        return _row_to_task(existing)

    new_title = fields["title"].strip() if "title" in fields else existing["title"]
    new_category = (
        fields["course_category"].strip() if "course_category" in fields else existing["course_category"]
    )
    if "due_date" in fields:
        new_due_date = fields["due_date"].isoformat() if fields["due_date"] is not None else None
    else:
        new_due_date = existing["due_date"]
    new_priority = fields.get("priority", existing["priority"])
    if "estimated_minutes" in fields and fields["estimated_minutes"] is None:
        raise MissingTimeEstimateError(new_title)
    new_minutes = fields.get("estimated_minutes", existing["estimated_minutes"])
    new_weightage = (
        fields["marks_weightage"] if "marks_weightage" in fields else existing["marks_weightage"]
    )
    new_status = fields.get("status", existing["status"])
    new_recurrence = fields.get("recurrence", existing["recurrence"])
    new_notes = fields["notes"].strip() if "notes" in fields else existing["notes"]

    now = _utc_now_iso()
    if new_status == "completed" and existing["status"] != "completed":
        completed_at = now
    elif new_status != "completed":
        completed_at = None
    else:
        completed_at = existing["completed_at"]

    slip_count = int(existing["slip_count"] or 0)
    last_slipped_at = existing["last_slipped_at"]
    if new_status == "missed" and existing["status"] != "missed":
        slip_count += 1
        last_slipped_at = now

    conn.execute(
        """
        UPDATE tasks
        SET title = ?, course_category = ?, due_date = ?, priority = ?,
            estimated_minutes = ?, marks_weightage = ?, status = ?, recurrence = ?,
            notes = ?, slip_count = ?, last_slipped_at = ?, completed_at = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            new_title,
            new_category,
            new_due_date,
            new_priority,
            new_minutes,
            new_weightage,
            new_status,
            new_recurrence,
            new_notes,
            slip_count,
            last_slipped_at,
            completed_at,
            now,
            task_id,
        ),
    )

    spawned_id: int | None = None
    if new_status == "completed" and existing["status"] != "completed" and new_recurrence != "none":
        next_due = advance_due_date(new_due_date, new_recurrence, clamp_to_future=True)
        duplicate = conn.execute(
            """
            SELECT id FROM tasks
            WHERE title = ? AND course_category = ? AND recurrence = ?
              AND COALESCE(due_date, '') = COALESCE(?, '')
              AND status IN ('pending', 'in_progress', 'missed')
            LIMIT 1
            """,
            (new_title, new_category, new_recurrence, next_due),
        ).fetchone()
        if duplicate is None:
            cursor = conn.execute(
                """
                INSERT INTO tasks (
                    title, course_category, due_date, priority, estimated_minutes, marks_weightage,
                    status, recurrence, notes, slip_count, last_slipped_at, completed_at, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?, 0, NULL, NULL, ?, ?)
                """,
                (
                    new_title,
                    new_category,
                    next_due,
                    new_priority,
                    new_minutes,
                    new_weightage,
                    new_recurrence,
                    new_notes,
                    now,
                    now,
                ),
            )
            spawned_id = cursor.lastrowid

    updated = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return _row_to_task(updated, spawned_next_task_id=spawned_id)


def delete_task(conn: sqlite3.Connection, task_id: int) -> None:
    cursor = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    if cursor.rowcount == 0:
        raise NotFoundError(f"Task {task_id} not found.")


_PRIORITY_ORDER: dict[str, int] = {
    "urgent": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
}


def list_today_checklist(
    conn: sqlite3.Connection,
    *,
    today_date: date | None = None,
    timezone_name: str = "Asia/Kolkata",
) -> TodayChecklistRead:
    """Return today's checklist ordered by priority and estimated minutes, plus live completion stats."""
    try:
        tz = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        tz = ZoneInfo("Asia/Kolkata")
    ref = today_date or datetime.now(tz).date()
    ref_iso = ref.isoformat()

    rows = conn.execute(
        """
        SELECT * FROM tasks
        WHERE status != 'cancelled'
          AND (
              (due_date IS NOT NULL AND due_date <= ? AND status IN ('pending', 'in_progress', 'missed'))
              OR due_date = ?
              OR (status = 'completed' AND completed_at IS NOT NULL)
          )
        """,
        (ref_iso, ref_iso),
    ).fetchall()

    selected: list[TaskRead] = []
    for row in rows:
        task = _row_to_task(row)
        if task.status == "completed":
            comp_local_date: str | None = None
            if task.completed_at:
                try:
                    dt = datetime.fromisoformat(task.completed_at)
                    comp_local_date = (dt.astimezone(tz) if dt.tzinfo else dt.replace(tzinfo=tz)).date().isoformat()
                except ValueError:
                    comp_local_date = task.completed_at[:10]
            if task.due_date != ref_iso and comp_local_date != ref_iso:
                continue
        selected.append(task)

    # Order unticked items before completed items, ordered by time estimate and priority.
    selected.sort(
        key=lambda t: (
            1 if t.status == "completed" else 0,
            _PRIORITY_ORDER.get(t.priority, 9),
            t.estimated_minutes,
            t.id,
        )
    )

    total_count = len(selected)
    done_count = sum(1 for t in selected if t.status == "completed")
    remaining_titles = [t.title for t in selected if t.status != "completed"]
    all_done = total_count > 0 and done_count == total_count

    return TodayChecklistRead(
        date=ref_iso,
        tasks=selected,
        total_count=total_count,
        done_count=done_count,
        remaining_titles=remaining_titles,
        all_done=all_done,
    )
