"""Placement preparation tracking service: topics, practice logs, mocks, and company tracker with cutoff warnings."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.exceptions import ConflictError, NotFoundError
from app.schemas.placement import (
    CompanyTrackerCreate,
    CompanyTrackerRead,
    CompanyTrackerUpdate,
    MockResultCreate,
    MockResultRead,
    PlacementTopicCreate,
    PlacementTopicRead,
    PlacementTopicUpdate,
    PracticeLogCreate,
    PracticeLogRead,
)
from app.services import academics_service


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _today_ist() -> date:
    try:
        return datetime.now(ZoneInfo("Asia/Kolkata")).date()
    except ZoneInfoNotFoundError:
        return datetime.now(UTC).date()


def create_topic(conn: sqlite3.Connection, payload: PlacementTopicCreate) -> PlacementTopicRead:
    now = _utc_now_iso()
    try:
        cursor = conn.execute(
            """
            INSERT INTO placement_topics (name, category, proficiency, status, target_date, notes, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.name.strip(),
                payload.category,
                payload.proficiency,
                payload.status,
                payload.target_date.isoformat() if payload.target_date else None,
                payload.notes.strip(),
                now,
                now,
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise ConflictError(f"Placement topic '{payload.name.strip()}' already exists.") from exc
    row = conn.execute("SELECT * FROM placement_topics WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return PlacementTopicRead(**dict(row))


def list_topics(conn: sqlite3.Connection, *, category: str | None = None) -> list[PlacementTopicRead]:
    if category is not None:
        rows = conn.execute(
            "SELECT * FROM placement_topics WHERE category = ? ORDER BY proficiency ASC, name ASC",
            (category,),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM placement_topics ORDER BY proficiency ASC, name ASC").fetchall()
    return [PlacementTopicRead(**dict(r)) for r in rows]


def update_topic(conn: sqlite3.Connection, topic_id: int, payload: PlacementTopicUpdate) -> PlacementTopicRead:
    existing = conn.execute("SELECT * FROM placement_topics WHERE id = ?", (topic_id,)).fetchone()
    if existing is None:
        raise NotFoundError(f"Placement topic {topic_id} not found.")
    fields = payload.model_dump(exclude_unset=True)
    if not fields:
        return PlacementTopicRead(**dict(existing))

    target_date = (
        fields["target_date"].isoformat()
        if "target_date" in fields and fields["target_date"] is not None
        else (None if "target_date" in fields else existing["target_date"])
    )
    try:
        conn.execute(
            """
            UPDATE placement_topics
            SET name = ?, category = ?, proficiency = ?, status = ?, target_date = ?, notes = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                fields["name"].strip() if "name" in fields else existing["name"],
                fields.get("category", existing["category"]),
                fields.get("proficiency", existing["proficiency"]),
                fields.get("status", existing["status"]),
                target_date,
                fields["notes"].strip() if "notes" in fields else existing["notes"],
                _utc_now_iso(),
                topic_id,
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise ConflictError("Topic name conflicts with an existing topic.") from exc
    updated = conn.execute("SELECT * FROM placement_topics WHERE id = ?", (topic_id,)).fetchone()
    return PlacementTopicRead(**dict(updated))


def delete_topic(conn: sqlite3.Connection, topic_id: int) -> None:
    cursor = conn.execute("DELETE FROM placement_topics WHERE id = ?", (topic_id,))
    if cursor.rowcount == 0:
        raise NotFoundError(f"Placement topic {topic_id} not found.")


def create_practice_log(conn: sqlite3.Connection, payload: PracticeLogCreate) -> PracticeLogRead:
    effective_category = payload.category
    if payload.topic_id is not None:
        topic = conn.execute(
            "SELECT id, category FROM placement_topics WHERE id = ?",
            (payload.topic_id,),
        ).fetchone()
        if topic is None:
            raise NotFoundError(f"Placement topic {payload.topic_id} not found.")
        if "category" not in payload.model_fields_set:
            effective_category = topic["category"]

    now = _utc_now_iso()
    cursor = conn.execute(
        """
        INSERT INTO practice_logs (
            topic_id, category, title, platform, difficulty, minutes_spent,
            solved, solved_without_ai, notes, logged_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            payload.topic_id,
            effective_category,
            payload.title.strip(),
            payload.platform.strip(),
            payload.difficulty,
            payload.minutes_spent,
            int(payload.solved),
            int(payload.solved_without_ai),
            payload.notes.strip(),
            now,
        ),
    )
    row = conn.execute(
        """
        SELECT p.*, t.name AS topic_name
        FROM practice_logs p
        LEFT JOIN placement_topics t ON t.id = p.topic_id
        WHERE p.id = ?
        """,
        (cursor.lastrowid,),
    ).fetchone()
    return _row_to_practice_log(row)


def _row_to_practice_log(row: sqlite3.Row) -> PracticeLogRead:
    keys = row.keys()
    return PracticeLogRead(
        id=row["id"],
        topic_id=row["topic_id"],
        topic_name=row["topic_name"],
        category=row["category"] if "category" in keys else "dsa",
        title=row["title"],
        platform=row["platform"],
        difficulty=row["difficulty"],
        minutes_spent=row["minutes_spent"],
        solved=bool(row["solved"]),
        solved_without_ai=bool(row["solved_without_ai"]),
        notes=row["notes"],
        logged_at=row["logged_at"],
    )


def list_practice_logs(conn: sqlite3.Connection, *, limit: int = 50) -> list[PracticeLogRead]:
    rows = conn.execute(
        """
        SELECT p.*, t.name AS topic_name
        FROM practice_logs p
        LEFT JOIN placement_topics t ON t.id = p.topic_id
        ORDER BY p.id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [_row_to_practice_log(r) for r in rows]


def create_mock_result(conn: sqlite3.Connection, payload: MockResultCreate) -> MockResultRead:
    now = _utc_now_iso()
    cursor = conn.execute(
        """
        INSERT INTO mock_results (title, company_or_type, mock_date, score, max_score, weak_areas, notes, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            payload.title.strip(),
            payload.company_or_type.strip(),
            payload.mock_date.isoformat(),
            payload.score,
            payload.max_score,
            payload.weak_areas.strip(),
            payload.notes.strip(),
            now,
        ),
    )
    row = conn.execute("SELECT * FROM mock_results WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return _row_to_mock(row)


def _row_to_mock(row: sqlite3.Row) -> MockResultRead:
    pct = round((float(row["score"]) / float(row["max_score"])) * 100.0, 2)
    return MockResultRead(
        id=row["id"],
        title=row["title"],
        company_or_type=row["company_or_type"],
        mock_date=row["mock_date"],
        score=row["score"],
        max_score=row["max_score"],
        percentage=pct,
        weak_areas=row["weak_areas"],
        notes=row["notes"],
        created_at=row["created_at"],
    )


def list_mock_results(conn: sqlite3.Connection) -> list[MockResultRead]:
    rows = conn.execute("SELECT * FROM mock_results ORDER BY mock_date DESC, id DESC").fetchall()
    return [_row_to_mock(r) for r in rows]


def _get_effective_cgpa(conn: sqlite3.Connection, override_cgpa: float | None = None) -> float | None:
    if override_cgpa is not None:
        return override_cgpa
    summary = academics_service.get_cgpa_summary_from_db(conn)
    if summary.recorded_cgpa is not None:
        return summary.recorded_cgpa
    user_row = conn.execute(
        "SELECT current_cgpa FROM users WHERE current_cgpa IS NOT NULL ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return float(user_row["current_cgpa"]) if user_row is not None else None


def _row_to_company(row: sqlite3.Row, current_cgpa: float | None) -> CompanyTrackerRead:
    keys = row.keys()
    rounds = json.loads(row["rounds_json"]) if "rounds_json" in keys and row["rounds_json"] else []
    min_cgpa = row["min_cgpa"]
    meets_cutoff: bool | None = None
    cutoff_warning: str | None = None

    if min_cgpa is not None and current_cgpa is not None:
        meets_cutoff = current_cgpa >= float(min_cgpa)
        if not meets_cutoff:
            gap = round(float(min_cgpa) - current_cgpa, 2)
            cutoff_warning = (
                f"Cutoff warning: your CGPA ({current_cgpa:.2f}) is below "
                f"{row['company_name']}'s {float(min_cgpa):.2f} cutoff (short by {gap:.2f})."
            )

    deadline_reminder: str | None = None
    if row["deadline_date"] and row["status"] in {"target", "applied"}:
        due = date.fromisoformat(str(row["deadline_date"])[:10])
        days_left = (due - _today_ist()).days
        if days_left < 0:
            deadline_reminder = f"Deadline passed {abs(days_left)} day(s) ago ({row['deadline_date']}) for {row['company_name']}."
        elif days_left == 0:
            deadline_reminder = f"Application deadline is TODAY ({row['deadline_date']}) for {row['company_name']}."
        elif days_left <= 7:
            deadline_reminder = f"Deadline in {days_left} day(s) ({row['deadline_date']}) for {row['company_name']}."

    return CompanyTrackerRead(
        id=row["id"],
        company_name=row["company_name"],
        role=row["role"],
        status=row["status"],
        min_cgpa=min_cgpa,
        deadline_date=row["deadline_date"],
        rounds=rounds,
        ctc_lpa=row["ctc_lpa"],
        notes=row["notes"],
        meets_cutoff=meets_cutoff,
        cutoff_warning=cutoff_warning,
        deadline_reminder=deadline_reminder,
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def create_company(
    conn: sqlite3.Connection,
    payload: CompanyTrackerCreate,
    *,
    current_cgpa: float | None = None,
) -> CompanyTrackerRead:
    company_name = payload.company_name.strip()
    role = payload.role.strip()
    duplicate = conn.execute(
        "SELECT id FROM company_tracker WHERE LOWER(company_name) = LOWER(?) AND LOWER(role) = LOWER(?)",
        (company_name, role),
    ).fetchone()
    if duplicate is not None:
        raise ConflictError(f"Company tracker entry for '{company_name}' ({role}) already exists.")

    now = _utc_now_iso()
    rounds_clean = [r.strip() for r in payload.rounds if r.strip()]
    cursor = conn.execute(
        """
        INSERT INTO company_tracker (
            company_name, role, status, min_cgpa, deadline_date, rounds_json, ctc_lpa, notes, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            company_name,
            role,
            payload.status,
            payload.min_cgpa,
            payload.deadline_date.isoformat() if payload.deadline_date else None,
            json.dumps(rounds_clean),
            payload.ctc_lpa,
            payload.notes.strip(),
            now,
            now,
        ),
    )
    row = conn.execute("SELECT * FROM company_tracker WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return _row_to_company(row, _get_effective_cgpa(conn, current_cgpa))


def list_companies(
    conn: sqlite3.Connection,
    *,
    status: str | None = None,
    current_cgpa: float | None = None,
) -> list[CompanyTrackerRead]:
    if status is not None:
        rows = conn.execute(
            "SELECT * FROM company_tracker WHERE status = ? ORDER BY deadline_date ASC, id DESC",
            (status,),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM company_tracker ORDER BY deadline_date ASC, id DESC").fetchall()
    eff_cgpa = _get_effective_cgpa(conn, current_cgpa)
    return [_row_to_company(r, eff_cgpa) for r in rows]


def update_company(
    conn: sqlite3.Connection,
    company_id: int,
    payload: CompanyTrackerUpdate,
    *,
    current_cgpa: float | None = None,
) -> CompanyTrackerRead:
    existing = conn.execute("SELECT * FROM company_tracker WHERE id = ?", (company_id,)).fetchone()
    if existing is None:
        raise NotFoundError(f"Company tracker entry {company_id} not found.")
    fields = payload.model_dump(exclude_unset=True)
    eff_cgpa = _get_effective_cgpa(conn, current_cgpa)
    if not fields:
        return _row_to_company(existing, eff_cgpa)

    deadline_date = (
        fields["deadline_date"].isoformat()
        if "deadline_date" in fields and fields["deadline_date"] is not None
        else (None if "deadline_date" in fields else existing["deadline_date"])
    )
    rounds_json = (
        json.dumps([r.strip() for r in fields["rounds"] if r.strip()])
        if "rounds" in fields and fields["rounds"] is not None
        else existing["rounds_json"]
    )
    conn.execute(
        """
        UPDATE company_tracker
        SET company_name = ?, role = ?, status = ?, min_cgpa = ?, deadline_date = ?,
            rounds_json = ?, ctc_lpa = ?, notes = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            fields["company_name"].strip() if "company_name" in fields else existing["company_name"],
            fields["role"].strip() if "role" in fields else existing["role"],
            fields.get("status", existing["status"]),
            fields["min_cgpa"] if "min_cgpa" in fields else existing["min_cgpa"],
            deadline_date,
            rounds_json,
            fields["ctc_lpa"] if "ctc_lpa" in fields else existing["ctc_lpa"],
            fields["notes"].strip() if "notes" in fields else existing["notes"],
            _utc_now_iso(),
            company_id,
        ),
    )
    updated = conn.execute("SELECT * FROM company_tracker WHERE id = ?", (company_id,)).fetchone()
    return _row_to_company(updated, eff_cgpa)


def delete_company(conn: sqlite3.Connection, company_id: int) -> None:
    cursor = conn.execute("DELETE FROM company_tracker WHERE id = ?", (company_id,))
    if cursor.rowcount == 0:
        raise NotFoundError(f"Company tracker entry {company_id} not found.")


def get_placement_summary(conn: sqlite3.Connection) -> dict[str, object]:
    """Return compact placement readiness metrics and cutoff alerts for API responses and chat context."""
    topics = conn.execute(
        "SELECT id, name, category, proficiency, status FROM placement_topics ORDER BY proficiency ASC"
    ).fetchall()
    log_stats = conn.execute(
        """
        SELECT
            COUNT(*) AS total_sessions,
            COALESCE(SUM(minutes_spent), 0) AS total_minutes,
            COALESCE(SUM(solved), 0) AS solved_count,
            COALESCE(SUM(solved_without_ai), 0) AS independent_count
        FROM practice_logs
        """
    ).fetchone()
    recent_mocks = conn.execute(
        "SELECT title, company_or_type, mock_date, score, max_score, weak_areas FROM mock_results ORDER BY mock_date DESC LIMIT 5"
    ).fetchall()
    companies = list_companies(conn)
    cutoff_warnings = [c.cutoff_warning for c in companies if c.cutoff_warning]
    deadline_reminders = [c.deadline_reminder for c in companies if c.deadline_reminder]

    return {
        "total_topics": len(topics),
        "weakest_topics": [dict(t) for t in topics[:3]],
        "practice_stats": dict(log_stats) if log_stats else {},
        "recent_mocks": [dict(m) for m in recent_mocks],
        "companies": [
            {
                "company_name": c.company_name,
                "role": c.role,
                "status": c.status,
                "min_cgpa": c.min_cgpa,
                "deadline_date": c.deadline_date,
                "rounds": c.rounds,
                "meets_cutoff": c.meets_cutoff,
                "cutoff_warning": c.cutoff_warning,
                "deadline_reminder": c.deadline_reminder,
            }
            for c in companies[:10]
        ],
        "cutoff_warnings": cutoff_warnings,
        "deadline_reminders": deadline_reminders,
    }
