"""Settings persistence, complete notebook JSON export, and confirmed account deletion."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.exceptions import ForbiddenError, ValidationDomainError
from app.schemas.settings import (
    DeleteAccountRequest,
    SettingsBundleRead,
    SettingsPreferencesRead,
    SettingsUpdateRequest,
)
from app.services import academics_service, auth_service, placement_service, tasks_service


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _ensure_settings_row(conn: sqlite3.Connection, user_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM user_settings WHERE user_id = ?", (user_id,)).fetchone()
    if row is None:
        now = _utc_now_iso()
        conn.execute(
            "INSERT INTO user_settings (user_id, theme, updated_at) VALUES (?, 'light', ?)",
            (user_id, now),
        )
        row = conn.execute("SELECT * FROM user_settings WHERE user_id = ?", (user_id,)).fetchone()
    return row


def _row_to_prefs(row: sqlite3.Row) -> SettingsPreferencesRead:
    keys = row.keys()
    return SettingsPreferencesRead(
        theme="light",
        notifications_enabled=bool(row["notifications_enabled"]),
        morning_plan_notify=bool(row["morning_plan_notify"]),
        evening_checkin_notify=bool(row["evening_checkin_notify"]),
        exam_reminder_notify=bool(row["exam_reminder_notify"]),
        quiet_hours_start=str(row["quiet_hours_start"]),
        quiet_hours_end=str(row["quiet_hours_end"]),
        routine_timezone=str(row["routine_timezone"]) if "routine_timezone" in keys else "Asia/Kolkata",
        morning_plan_time=str(row["morning_plan_time"]) if "morning_plan_time" in keys else "07:00",
        evening_checkin_time=str(row["evening_checkin_time"]) if "evening_checkin_time" in keys else "22:00",
        updated_at=str(row["updated_at"]),
    )


def get_settings_bundle(conn: sqlite3.Connection, user_row: sqlite3.Row) -> SettingsBundleRead:
    pref_row = _ensure_settings_row(conn, int(user_row["id"]))
    return SettingsBundleRead(
        user=auth_service.row_to_user(user_row),
        preferences=_row_to_prefs(pref_row),
    )


def update_settings_bundle(
    conn: sqlite3.Connection,
    user_row: sqlite3.Row,
    payload: SettingsUpdateRequest,
) -> SettingsBundleRead:
    user_id = int(user_row["id"])
    now = _utc_now_iso()
    pref_row = _ensure_settings_row(conn, user_id)

    fields = payload.model_dump(exclude_unset=True)
    if any(
        k in fields
        for k in (
            "name",
            "college",
            "year_of_study",
            "current_cgpa",
            "target_cgpa",
            "weekly_free_hours",
            "best_study_time",
        )
    ):
        conn.execute(
            """
            UPDATE users
            SET name = ?, college = ?, year_of_study = ?, current_cgpa = ?,
                target_cgpa = ?, weekly_free_hours = ?, best_study_time = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                str(fields["name"]).strip() if "name" in fields and fields["name"] is not None else user_row["name"],
                str(fields["college"]).strip()
                if "college" in fields and fields["college"] is not None
                else user_row["college"],
                str(fields["year_of_study"]).strip()
                if "year_of_study" in fields and fields["year_of_study"] is not None
                else user_row["year_of_study"],
                fields["current_cgpa"] if "current_cgpa" in fields else user_row["current_cgpa"],
                fields["target_cgpa"] if "target_cgpa" in fields else user_row["target_cgpa"],
                fields["weekly_free_hours"] if "weekly_free_hours" in fields else user_row["weekly_free_hours"],
                fields.get("best_study_time", user_row["best_study_time"]),
                now,
                user_id,
            ),
        )

    if any(
        k in fields
        for k in (
            "theme",
            "notifications_enabled",
            "morning_plan_notify",
            "evening_checkin_notify",
            "exam_reminder_notify",
            "quiet_hours_start",
            "quiet_hours_end",
            "routine_timezone",
            "morning_plan_time",
            "evening_checkin_time",
        )
    ):
        tz_val = fields.get("routine_timezone")
        if tz_val is not None:
            tz_clean = str(tz_val).strip()
            try:
                ZoneInfo(tz_clean)
            except ZoneInfoNotFoundError as exc:
                raise ValidationDomainError(f"Unknown timezone '{tz_clean}'.") from exc
        else:
            tz_clean = str(pref_row["routine_timezone"]) if "routine_timezone" in pref_row.keys() else "Asia/Kolkata"

        morning_val = fields.get(
            "morning_plan_time",
            str(pref_row["morning_plan_time"]) if "morning_plan_time" in pref_row.keys() else "07:00",
        )
        evening_val = fields.get(
            "evening_checkin_time",
            str(pref_row["evening_checkin_time"]) if "evening_checkin_time" in pref_row.keys() else "22:00",
        )

        conn.execute(
            """
            UPDATE user_settings
            SET theme = ?, notifications_enabled = ?, morning_plan_notify = ?,
                evening_checkin_notify = ?, exam_reminder_notify = ?,
                quiet_hours_start = ?, quiet_hours_end = ?,
                routine_timezone = ?, morning_plan_time = ?, evening_checkin_time = ?,
                updated_at = ?
            WHERE user_id = ?
            """,
            (
                "light",
                int(bool(fields.get("notifications_enabled", bool(pref_row["notifications_enabled"])))),
                int(bool(fields.get("morning_plan_notify", bool(pref_row["morning_plan_notify"])))),
                int(bool(fields.get("evening_checkin_notify", bool(pref_row["evening_checkin_notify"])))),
                int(bool(fields.get("exam_reminder_notify", bool(pref_row["exam_reminder_notify"])))),
                fields.get("quiet_hours_start", pref_row["quiet_hours_start"]),
                fields.get("quiet_hours_end", pref_row["quiet_hours_end"]),
                tz_clean,
                morning_val,
                evening_val,
                now,
                user_id,
            ),
        )

    fresh_user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    fresh_pref = conn.execute("SELECT * FROM user_settings WHERE user_id = ?", (user_id,)).fetchone()
    return SettingsBundleRead(
        user=auth_service.row_to_user(fresh_user),
        preferences=_row_to_prefs(fresh_pref),
    )


def export_user_notebook(conn: sqlite3.Connection, user_row: sqlite3.Row) -> dict[str, object]:
    """Return complete JSON export of the student's notebook (excluding sensitive credentials/tokens)."""
    user_id = int(user_row["id"])
    bundle = get_settings_bundle(conn, user_row)
    onboarding_row = conn.execute("SELECT * FROM onboarding_progress WHERE user_id = ?", (user_id,)).fetchone()

    courses = academics_service.list_courses(conn)
    topics_by_course: dict[int, list[dict[str, object]]] = {}
    for c in courses:
        topics_by_course[c.id] = [t.model_dump() for t in academics_service.list_course_topics(conn, c.id)]

    weak_points = [dict(r) for r in conn.execute("SELECT * FROM weak_points ORDER BY id DESC").fetchall()]
    memories = [
        {
            "id": r["id"],
            "kind": r["kind"],
            "title": r["title"],
            "content": r["content"],
            "tags": r["tags"],
            "created_at": r["created_at"],
        }
        for r in conn.execute("SELECT id, kind, title, content, tags, created_at FROM memories ORDER BY id DESC").fetchall()
    ]
    daily_plans = [
        {
            "plan_date": r["plan_date"],
            "summary_text": r["summary_text"],
            "total_estimated_minutes": r["total_estimated_minutes"],
            "created_at": r["created_at"],
        }
        for r in conn.execute("SELECT plan_date, summary_text, total_estimated_minutes, created_at FROM daily_plans ORDER BY plan_date DESC").fetchall()
    ]
    daily_reviews = [
        dict(r)
        for r in conn.execute(
            "SELECT review_date, completed_count, incomplete_count, user_reflection, status, reviewed_at FROM daily_reviews ORDER BY review_date DESC"
        ).fetchall()
    ]
    roadmaps = [
        {
            "id": r["id"],
            "summary_text": r["summary_text"],
            "completed_weeks": json.loads(r["completed_weeks_json"] or "[]"),
            "created_at": r["created_at"],
        }
        for r in conn.execute("SELECT id, summary_text, completed_weeks_json, created_at FROM placement_roadmaps ORDER BY id DESC").fetchall()
    ]

    return {
        "schema_version": "sensei-export-v1",
        "exported_at": _utc_now_iso(),
        "user": bundle.user.model_dump(),
        "preferences": bundle.preferences.model_dump(),
        "onboarding": {
            "current_step": int(onboarding_row["current_step"]) if onboarding_row else 1,
            "is_completed": bool(onboarding_row["is_completed"]) if onboarding_row else False,
        },
        "academics": {
            "grading_scale": [b.model_dump() for b in academics_service.get_grading_scale(conn)],
            "semesters": [s.model_dump() for s in academics_service.list_semester_records(conn)],
            "courses": [c.model_dump() for c in courses],
            "topics_by_course": topics_by_course,
            "assessments": [a.model_dump() for a in academics_service.list_assessments(conn)],
            "cgpa_summary": academics_service.get_cgpa_summary_from_db(conn).model_dump(),
            "study_sessions": [s.model_dump() for s in academics_service.list_study_sessions(conn, limit=200)],
            "weak_points": weak_points,
        },
        "tasks": [t.model_dump() for t in tasks_service.list_tasks(conn)],
        "placement": {
            "topics": [t.model_dump() for t in placement_service.list_topics(conn)],
            "practice_logs": [p.model_dump() for p in placement_service.list_practice_logs(conn, limit=200)],
            "mock_results": [m.model_dump() for m in placement_service.list_mock_results(conn)],
            "companies": [c.model_dump() for c in placement_service.list_companies(conn)],
            "roadmaps": roadmaps,
        },
        "memories": memories,
        "daily_plans": daily_plans,
        "daily_reviews": daily_reviews,
    }


def delete_user_account(
    conn: sqlite3.Connection,
    user_row: sqlite3.Row,
    payload: DeleteAccountRequest,
) -> None:
    expected_email = str(user_row["email"]).strip().lower()
    if payload.confirm_email.strip().lower() != expected_email:
        raise ValidationDomainError("Confirmation email does not match your account email.")

    pw_hash = str(user_row["password_hash"] or "")
    if pw_hash:
        ok, _ = auth_service.verify_password(payload.password, pw_hash)
        if not ok:
            raise ForbiddenError("Incorrect password. Account was not deleted.")

    conn.execute("DELETE FROM users WHERE id = ?", (int(user_row["id"]),))
