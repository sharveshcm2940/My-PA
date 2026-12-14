"""Web Push subscription persistence, quiet-hours checking, and scheduled notifications."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, time, timedelta
from typing import Any

from pywebpush import WebPushException, webpush

from app.config import Settings
from app.schemas.notifications import NotificationDeliveryRead, NotificationType, PushSubscriptionRequest


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _parse_hhmm(raw: str) -> time:
    hh, mm = raw.strip().split(":", 1)
    return time(hour=int(hh), minute=int(mm))


def is_within_quiet_hours(now_local: datetime, quiet_start: str, quiet_end: str) -> bool:
    """
    Check whether local time `now_local` falls inside [quiet_start, quiet_end).

    Supports overnight windows such as 22:30 -> 07:00 as well as same-day windows.
    """
    start_t = _parse_hhmm(quiet_start)
    end_t = _parse_hhmm(quiet_end)
    cur_t = now_local.time().replace(tzinfo=None)

    if start_t == end_t:
        return False
    if start_t < end_t:
        return start_t <= cur_t < end_t
    return cur_t >= start_t or cur_t < end_t


def save_subscription(conn: sqlite3.Connection, user_id: int, payload: PushSubscriptionRequest) -> None:
    now = _utc_now_iso()
    conn.execute(
        """
        INSERT INTO push_subscriptions (user_id, endpoint, p256dh, auth, user_agent, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(endpoint) DO UPDATE SET
            user_id = excluded.user_id,
            p256dh = excluded.p256dh,
            auth = excluded.auth,
            user_agent = excluded.user_agent
        """,
        (
            user_id,
            payload.endpoint.strip(),
            payload.keys.p256dh.strip(),
            payload.keys.auth.strip(),
            payload.user_agent.strip(),
            now,
        ),
    )


def remove_subscription(conn: sqlite3.Connection, user_id: int, endpoint: str | None = None) -> int:
    if endpoint:
        cur = conn.execute(
            "DELETE FROM push_subscriptions WHERE user_id = ? AND endpoint = ?",
            (user_id, endpoint.strip()),
        )
    else:
        cur = conn.execute("DELETE FROM push_subscriptions WHERE user_id = ?", (user_id,))
    return int(cur.rowcount)


def get_subscription_count(conn: sqlite3.Connection, user_id: int) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM push_subscriptions WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    return int(row[0]) if row else 0


def _deliver_web_push(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    notif_type: NotificationType,
    dedupe_key: str,
    title: str,
    body: str,
    url: str,
    settings: Settings,
    sender_fn: Any = webpush,
) -> NotificationDeliveryRead | None:
    if conn.execute("SELECT 1 FROM notification_deliveries WHERE dedupe_key = ?", (dedupe_key,)).fetchone():
        return None

    subs = conn.execute(
        "SELECT endpoint, p256dh, auth FROM push_subscriptions WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    if not subs:
        return None

    status = "sent"
    if settings.vapid_public_key and settings.vapid_private_key:
        payload_json = json.dumps({"title": title, "body": body, "url": url, "type": notif_type})
        any_ok = False
        for sub in subs:
            try:
                sender_fn(
                    subscription_info={
                        "endpoint": sub["endpoint"],
                        "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]},
                    },
                    data=payload_json,
                    vapid_private_key=settings.vapid_private_key,
                    vapid_claims={"sub": settings.vapid_subject},
                )
                any_ok = True
            except WebPushException as exc:
                if exc.response is not None and exc.response.status_code in {404, 410}:
                    conn.execute("DELETE FROM push_subscriptions WHERE endpoint = ?", (sub["endpoint"],))
            except (OSError, ValueError, RuntimeError):
                continue
        if not any_ok:
            status = "failed"

    now = _utc_now_iso()
    cur = conn.execute(
        """
        INSERT INTO notification_deliveries (user_id, notification_type, dedupe_key, title, body, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (user_id, notif_type, dedupe_key, title, body, status, now),
    )
    return NotificationDeliveryRead(
        id=int(cur.lastrowid),
        notification_type=notif_type,
        title=title,
        body=body,
        status=status,  # type: ignore[arg-type]
        created_at=now,
    )


def evaluate_and_send_for_user(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    now_local: datetime,
    settings: Settings,
    sender_fn: Any = webpush,
) -> list[NotificationDeliveryRead]:
    """Evaluate all 4 opt-in reminder rules for a user while respecting quiet hours."""
    pref = conn.execute("SELECT * FROM user_settings WHERE user_id = ?", (user_id,)).fetchone()
    if pref is not None and int(pref["notifications_enabled"]) == 0:
        return []

    quiet_start = str(pref["quiet_hours_start"]) if pref else "22:30"
    quiet_end = str(pref["quiet_hours_end"]) if pref else "07:00"
    morning_on = bool(int(pref["morning_plan_notify"])) if pref else True
    evening_on = bool(int(pref["evening_checkin_notify"])) if pref else True
    exam_on = bool(int(pref["exam_reminder_notify"])) if pref else True

    candidates: list[tuple[NotificationType, str, str, str, str]] = []
    today_str = now_local.date().isoformat()
    hm = (now_local.hour, now_local.minute)

    if morning_on and hm >= (settings.daily_plan_hour, settings.daily_plan_minute):
        plan_row = conn.execute(
            "SELECT total_estimated_minutes FROM daily_plans WHERE plan_date = ?", (today_str,)
        ).fetchone()
        mins = int(plan_row["total_estimated_minutes"]) if plan_row else 0
        candidates.append(
            (
                "morning_plan",
                f"{user_id}:morning:{today_str}",
                "Sensei — Today's Plan Ready",
                f"Three priorities queued ({mins}m planned). Open your notebook to start.",
                "/today",
            )
        )

    # Task due in 1 hour: default end-of-day target is 23:00 IST (1h warning in 22:00..22:59),
    # or explicit `@HH:MM` timestamp in task notes within the next 60 minutes.
    pending_today = conn.execute(
        "SELECT id, title, due_date, notes FROM tasks WHERE status IN ('pending', 'in_progress') AND due_date = ?",
        (today_str,),
    ).fetchall()
    for t in pending_today:
        notes_str = str(t["notes"] or "")
        due_hour, due_minute = 23, 0
        if "@" in notes_str:
            after_at = notes_str.split("@", 1)[1][:5]
            if len(after_at) == 5 and after_at[2] == ":" and after_at[:2].isdigit() and after_at[3:].isdigit():
                due_hour, due_minute = int(after_at[:2]), int(after_at[3:])
        due_dt = now_local.replace(hour=due_hour, minute=due_minute, second=0, microsecond=0)
        delta_mins = (due_dt - now_local).total_seconds() / 60.0
        if 0 < delta_mins <= 60:
            candidates.append(
                (
                    "task_due_1h",
                    f"{user_id}:task1h:{t['id']}:{today_str}",
                    "Task due in 1 hour",
                    f"'{t['title']}' is due around {due_hour:02d}:{due_minute:02d}.",
                    "/tasks",
                )
            )

    if evening_on and hm >= (settings.daily_review_hour, settings.daily_review_minute):
        candidates.append(
            (
                "evening_checkin",
                f"{user_id}:evening:{today_str}",
                "Sensei — Evening Check-in",
                "Mark what got done today and move any unfinished work cleanly.",
                "/today",
            )
        )

    if exam_on:
        in_3_days = (now_local.date() + timedelta(days=3)).isoformat()
        exams = conn.execute(
            """
            SELECT a.id, a.title, a.exam_date, c.code
            FROM assessments a JOIN courses c ON c.id = a.course_id
            WHERE a.status = 'upcoming' AND a.exam_date = ?
            """,
            (in_3_days,),
        ).fetchall()
        for ex in exams:
            candidates.append(
                (
                    "exam_3_days",
                    f"{user_id}:exam3d:{ex['id']}:{today_str}",
                    f"Exam in 3 days: {ex['code']}",
                    f"{ex['title']} is scheduled for {ex['exam_date']}. Check your revision queue.",
                    "/study",
                )
            )

    if not candidates:
        return []

    if is_within_quiet_hours(now_local, quiet_start, quiet_end):
        results: list[NotificationDeliveryRead] = []
        now_iso = _utc_now_iso()
        for notif_type, dedupe_key, title, body, _url in candidates:
            if conn.execute("SELECT 1 FROM notification_deliveries WHERE dedupe_key = ?", (dedupe_key,)).fetchone():
                continue
            cur = conn.execute(
                """
                INSERT INTO notification_deliveries (user_id, notification_type, dedupe_key, title, body, status, created_at)
                VALUES (?, ?, ?, ?, ?, 'skipped_quiet_hours', ?)
                """,
                (user_id, notif_type, dedupe_key, title, body, now_iso),
            )
            results.append(
                NotificationDeliveryRead(
                    id=int(cur.lastrowid),
                    notification_type=notif_type,
                    title=title,
                    body=body,
                    status="skipped_quiet_hours",
                    created_at=now_iso,
                )
            )
        return results

    sent: list[NotificationDeliveryRead] = []
    for notif_type, dedupe_key, title, body, url in candidates:
        res = _deliver_web_push(
            conn,
            user_id=user_id,
            notif_type=notif_type,
            dedupe_key=dedupe_key,
            title=title,
            body=body,
            url=url,
            settings=settings,
            sender_fn=sender_fn,
        )
        if res is not None:
            sent.append(res)
    return sent


def dispatch_due_notifications(
    conn: sqlite3.Connection,
    *,
    now_local: datetime,
    settings: Settings,
) -> list[NotificationDeliveryRead]:
    """Dispatch notifications across all users with registered push subscriptions."""
    user_ids = [
        int(r["user_id"])
        for r in conn.execute("SELECT DISTINCT user_id FROM push_subscriptions").fetchall()
    ]
    all_results: list[NotificationDeliveryRead] = []
    for uid in user_ids:
        all_results.extend(
            evaluate_and_send_for_user(conn, user_id=uid, now_local=now_local, settings=settings)
        )
    return all_results
