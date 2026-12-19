"""Web Push subscription persistence, routine scheduling (7 AM / 10 PM), carry-over, and in-app notification centre."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pywebpush import WebPushException, webpush

from app.config import Settings
from app.exceptions import NotFoundError, ValidationDomainError
from app.schemas.notifications import (
    DailyRoutineItemCreate,
    DailyRoutineItemRead,
    DailyRoutineItemUpdate,
    DailyRoutineToggleRequest,
    EveningRoutineActionRequest,
    EveningRoutineActionResponse,
    EveningRoutineTaskRef,
    InAppNotificationCenterRead,
    InAppRoutineCard,
    NotificationDeliveryRead,
    NotificationType,
    PushSubscriptionRequest,
    RoutineActionButton,
    RoutineDayDot,
    RoutineHabitRef,
    RoutineSettingsRead,
    RoutineSettingsUpdate,
    TodayRoutineSummaryRead,
)
from app.schemas.tasks import TaskUpdate
from app.services import tasks_service


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _parse_hhmm(raw: str) -> time:
    hh, mm = raw.strip().split(":", 1)
    return time(hour=int(hh), minute=int(mm))


def _resolve_tz(tz_name: str | None, fallback: str = "Asia/Kolkata") -> tuple[str, ZoneInfo]:
    candidate = (tz_name or fallback or "Asia/Kolkata").strip()
    try:
        return candidate, ZoneInfo(candidate)
    except ZoneInfoNotFoundError:
        try:
            return fallback, ZoneInfo(fallback)
        except ZoneInfoNotFoundError:
            return "Asia/Kolkata", ZoneInfo("Asia/Kolkata")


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


def _ensure_user_settings(conn: sqlite3.Connection, user_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM user_settings WHERE user_id = ?", (user_id,)).fetchone()
    if row is None:
        now = _utc_now_iso()
        conn.execute(
            """
            INSERT INTO user_settings (user_id, theme, updated_at)
            VALUES (?, 'light', ?)
            """,
            (user_id, now),
        )
        row = conn.execute("SELECT * FROM user_settings WHERE user_id = ?", (user_id,)).fetchone()
    return row


def get_routine_settings(conn: sqlite3.Connection, user_id: int, settings: Settings) -> RoutineSettingsRead:
    pref = _ensure_user_settings(conn, user_id)
    keys = pref.keys()
    return RoutineSettingsRead(
        morning_plan_time=str(pref["morning_plan_time"]) if "morning_plan_time" in keys else f"{settings.daily_plan_hour:02d}:{settings.daily_plan_minute:02d}",
        evening_checkin_time=str(pref["evening_checkin_time"]) if "evening_checkin_time" in keys else "22:00",
        routine_timezone=str(pref["routine_timezone"]) if "routine_timezone" in keys else settings.timezone,
        notifications_enabled=bool(pref["notifications_enabled"]),
        morning_plan_notify=bool(pref["morning_plan_notify"]),
        evening_checkin_notify=bool(pref["evening_checkin_notify"]),
        exam_reminder_notify=bool(pref["exam_reminder_notify"]),
        quiet_hours_start=str(pref["quiet_hours_start"]),
        quiet_hours_end=str(pref["quiet_hours_end"]),
    )


def update_routine_settings(
    conn: sqlite3.Connection,
    user_id: int,
    payload: RoutineSettingsUpdate,
    settings: Settings,
) -> RoutineSettingsRead:
    current = get_routine_settings(conn, user_id, settings)
    fields = payload.model_dump(exclude_unset=True)
    tz_name = str(fields.get("routine_timezone", current.routine_timezone)).strip()
    try:
        ZoneInfo(tz_name)
    except ZoneInfoNotFoundError as exc:
        raise ValidationDomainError(f"Unknown timezone '{tz_name}'.") from exc

    now = _utc_now_iso()
    conn.execute(
        """
        UPDATE user_settings
        SET morning_plan_time = ?,
            evening_checkin_time = ?,
            routine_timezone = ?,
            notifications_enabled = ?,
            morning_plan_notify = ?,
            evening_checkin_notify = ?,
            exam_reminder_notify = ?,
            quiet_hours_start = ?,
            quiet_hours_end = ?,
            updated_at = ?
        WHERE user_id = ?
        """,
        (
            fields.get("morning_plan_time", current.morning_plan_time),
            fields.get("evening_checkin_time", current.evening_checkin_time),
            tz_name,
            int(bool(fields.get("notifications_enabled", current.notifications_enabled))),
            int(bool(fields.get("morning_plan_notify", current.morning_plan_notify))),
            int(bool(fields.get("evening_checkin_notify", current.evening_checkin_notify))),
            int(bool(fields.get("exam_reminder_notify", current.exam_reminder_notify))),
            fields.get("quiet_hours_start", current.quiet_hours_start),
            fields.get("quiet_hours_end", current.quiet_hours_end),
            now,
            user_id,
        ),
    )
    return get_routine_settings(conn, user_id, settings)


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


def list_daily_routine(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    settings: Settings,
    today_date: date | None = None,
    include_inactive: bool = False,
) -> TodayRoutineSummaryRead:
    """List user's daily routine steps with today's adherence and 7-day history."""
    routine_cfg = get_routine_settings(conn, user_id, settings)
    _tz_name, user_tz = _resolve_tz(routine_cfg.routine_timezone, settings.timezone)
    ref = today_date or datetime.now(user_tz).date()
    ref_iso = ref.isoformat()
    start_day = ref - timedelta(days=6)

    where_active = "" if include_inactive else "AND is_active = 1"
    rows = conn.execute(
        f"""
        SELECT * FROM daily_routine_items
        WHERE user_id = ? {where_active}
        ORDER BY is_active DESC, time_slot ASC, sort_order ASC, id ASC
        """,
        (user_id,),
    ).fetchall()

    log_rows = conn.execute(
        """
        SELECT routine_item_id, log_date, status, reason
        FROM daily_routine_logs
        WHERE user_id = ? AND log_date >= ? AND log_date <= ?
        """,
        (user_id, start_day.isoformat(), ref_iso),
    ).fetchall()
    log_map: dict[tuple[int, str], tuple[str, str]] = {
        (int(r["routine_item_id"]), str(r["log_date"])): (str(r["status"]), str(r["reason"] or ""))
        for r in log_rows
    }

    items: list[DailyRoutineItemRead] = []
    followed_count = 0
    skipped_count = 0
    pending_count = 0

    for row in rows:
        iid = int(row["id"])
        today_status, today_reason = log_map.get((iid, ref_iso), ("pending", ""))
        dots: list[RoutineDayDot] = []
        weekly_followed = 0
        for offset in range(7):
            d = start_day + timedelta(days=offset)
            d_iso = d.isoformat()
            st = log_map.get((iid, d_iso), ("pending", ""))[0]
            if st == "followed":
                weekly_followed += 1
            dots.append(RoutineDayDot(date=d_iso, label=d.strftime("%a")[:2], status=st))  # type: ignore[arg-type]

        if bool(row["is_active"]):
            if today_status == "followed":
                followed_count += 1
            elif today_status == "skipped":
                skipped_count += 1
            else:
                pending_count += 1

        items.append(
            DailyRoutineItemRead(
                id=iid,
                title=str(row["title"]),
                time_slot=str(row["time_slot"]),
                duration_minutes=int(row["duration_minutes"]),
                category=str(row["category"]),
                is_active=bool(row["is_active"]),
                sort_order=int(row["sort_order"]),
                today_status=today_status,  # type: ignore[arg-type]
                today_reason=today_reason,
                weekly_followed=weekly_followed,
                last_7_days=dots,
                created_at=str(row["created_at"]),
                updated_at=str(row["updated_at"]),
            )
        )

    active_total = sum(1 for it in items if it.is_active)
    adherence = round((followed_count / active_total) * 100) if active_total > 0 else 0
    return TodayRoutineSummaryRead(
        date=ref_iso,
        total_count=active_total,
        followed_count=followed_count,
        skipped_count=skipped_count,
        pending_count=pending_count,
        adherence_percent=adherence,
        items=items,
    )


def create_daily_routine_item(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    payload: DailyRoutineItemCreate,
    settings: Settings,
) -> DailyRoutineItemRead:
    now = _utc_now_iso()
    max_order = conn.execute(
        "SELECT COALESCE(MAX(sort_order), 0) FROM daily_routine_items WHERE user_id = ?",
        (user_id,),
    ).fetchone()[0]
    cur = conn.execute(
        """
        INSERT INTO daily_routine_items
            (user_id, title, time_slot, duration_minutes, category, is_active, sort_order, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            payload.title.strip(),
            payload.time_slot,
            payload.duration_minutes,
            payload.category.strip() or "study",
            int(payload.is_active),
            int(max_order) + 1,
            now,
            now,
        ),
    )
    created_id = int(cur.lastrowid)
    summary = list_daily_routine(conn, user_id=user_id, settings=settings, include_inactive=True)
    return next(it for it in summary.items if it.id == created_id)


def update_daily_routine_item(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    item_id: int,
    payload: DailyRoutineItemUpdate,
    settings: Settings,
) -> DailyRoutineItemRead:
    existing = conn.execute(
        "SELECT * FROM daily_routine_items WHERE id = ? AND user_id = ?",
        (item_id, user_id),
    ).fetchone()
    if existing is None:
        raise NotFoundError(f"Routine item {item_id} not found.")
    fields = payload.model_dump(exclude_unset=True)
    now = _utc_now_iso()
    conn.execute(
        """
        UPDATE daily_routine_items
        SET title = ?, time_slot = ?, duration_minutes = ?, category = ?,
            is_active = ?, sort_order = ?, updated_at = ?
        WHERE id = ? AND user_id = ?
        """,
        (
            str(fields["title"]).strip() if "title" in fields else existing["title"],
            fields.get("time_slot", existing["time_slot"]),
            fields.get("duration_minutes", existing["duration_minutes"]),
            str(fields["category"]).strip() if "category" in fields else existing["category"],
            int(bool(fields.get("is_active", bool(existing["is_active"])))),
            fields.get("sort_order", existing["sort_order"]),
            now,
            item_id,
            user_id,
        ),
    )
    summary = list_daily_routine(conn, user_id=user_id, settings=settings, include_inactive=True)
    return next(it for it in summary.items if it.id == item_id)


def delete_daily_routine_item(conn: sqlite3.Connection, *, user_id: int, item_id: int) -> None:
    cur = conn.execute(
        "DELETE FROM daily_routine_items WHERE id = ? AND user_id = ?",
        (item_id, user_id),
    )
    if cur.rowcount == 0:
        raise NotFoundError(f"Routine item {item_id} not found.")


def load_starter_daily_routine(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    settings: Settings,
) -> TodayRoutineSummaryRead:
    """Create starter study/placement routine blocks if the user asks to populate defaults."""
    starters = [
        ("07:30", "Plan top 3 priorities & quick brain dump", 15, "planning"),
        ("08:00", "Focused coding & logic practice (without AI)", 60, "placement"),
        ("18:30", "Core semester subject revision block", 60, "study"),
        ("21:15", "Flashcards & spaced weak-topic review", 25, "revision"),
    ]
    existing_titles = {
        str(r["title"]).strip().lower()
        for r in conn.execute("SELECT title FROM daily_routine_items WHERE user_id = ?", (user_id,)).fetchall()
    }
    for slot, title, mins, cat in starters:
        if title.lower() not in existing_titles:
            create_daily_routine_item(
                conn,
                user_id=user_id,
                payload=DailyRoutineItemCreate(
                    title=title,
                    time_slot=slot,
                    duration_minutes=mins,
                    category=cat,
                    is_active=True,
                ),
                settings=settings,
            )
    return list_daily_routine(conn, user_id=user_id, settings=settings, include_inactive=False)


def toggle_daily_routine_log(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    item_id: int,
    payload: DailyRoutineToggleRequest,
    settings: Settings,
) -> TodayRoutineSummaryRead:
    existing = conn.execute(
        "SELECT id FROM daily_routine_items WHERE id = ? AND user_id = ?",
        (item_id, user_id),
    ).fetchone()
    if existing is None:
        raise NotFoundError(f"Routine item {item_id} not found.")

    routine_cfg = get_routine_settings(conn, user_id, settings)
    _tz_name, user_tz = _resolve_tz(routine_cfg.routine_timezone, settings.timezone)
    target_date = payload.log_date[:10] if payload.log_date else datetime.now(user_tz).date().isoformat()
    now = _utc_now_iso()
    conn.execute(
        """
        INSERT INTO daily_routine_logs (user_id, routine_item_id, log_date, status, reason, checked_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(routine_item_id, log_date) DO UPDATE SET
            status = excluded.status,
            reason = excluded.reason,
            checked_at = excluded.checked_at
        """,
        (
            user_id,
            item_id,
            target_date,
            payload.status,
            payload.reason.strip(),
            now if payload.status != "pending" else None,
        ),
    )
    return list_daily_routine(
        conn,
        user_id=user_id,
        settings=settings,
        today_date=date.fromisoformat(target_date),
        include_inactive=False,
    )


def _build_morning_message(
    conn: sqlite3.Connection,
    *,
    user_name: str,
    today_date: date,
    tz_name: str,
    user_id: int | None = None,
    settings: Settings | None = None,
) -> tuple[str, str, dict[str, Any]]:
    checklist = tasks_service.list_today_checklist(conn, today_date=today_date, timezone_name=tz_name)
    first_name = (user_name or "").strip().split()[0] if (user_name or "").strip() else "there"
    title = f"Morning, {first_name}. Here's today's list."

    routine_refs: list[dict[str, Any]] = []
    if user_id is not None and settings is not None:
        r_sum = list_daily_routine(conn, user_id=user_id, settings=settings, today_date=today_date)
        routine_refs = [
            {
                "id": it.id,
                "title": it.title,
                "time_slot": it.time_slot,
                "duration_minutes": it.duration_minutes,
                "category": it.category,
                "status": it.today_status,
            }
            for it in r_sum.items
            if it.today_status != "followed"
        ]

    unticked = [t for t in checklist.tasks if t.status != "completed"]
    actions = [
        {"action": "open_list", "title": "Open list"},
        {"action": "add_more", "title": "Add more"},
    ]

    combined_labels = [t.title for t in unticked] + [
        f"{r['time_slot']} {r['title']}" for r in routine_refs
    ]
    if not combined_labels:
        if checklist.done_count > 0:
            body = f"All {checklist.done_count} item(s) done already. Add more if anything comes up."
            is_empty = False
        else:
            body = "Nothing on your list yet. Tell me what you need to do today."
            is_empty = True
    else:
        names = ", ".join(combined_labels[:5])
        extra = f", and {len(combined_labels) - 5} more" if len(combined_labels) > 5 else ""
        body = f"{names}{extra}"
        is_empty = False

    payload: dict[str, Any] = {
        "kind": "morning_plan",
        "is_empty": is_empty,
        "all_done": checklist.all_done and len(routine_refs) == 0,
        "actions": actions,
        "items": [
            {
                "id": t.id,
                "title": t.title,
                "course_category": t.course_category,
                "estimated_minutes": t.estimated_minutes,
                "due_date": t.due_date,
                "carried_over": t.carried_over,
            }
            for t in unticked
        ],
        "routine_items": routine_refs,
        "total_today_count": checklist.total_count,
        "done_today_count": checklist.done_count,
    }
    return title, body, payload


def _build_evening_message(
    conn: sqlite3.Connection,
    *,
    today_date: date,
    tz_name: str,
    user_id: int | None = None,
    settings: Settings | None = None,
) -> tuple[str, str, dict[str, Any]]:
    checklist = tasks_service.list_today_checklist(conn, today_date=today_date, timezone_name=tz_name)
    unticked = [t for t in checklist.tasks if t.status != "completed"]

    routine_total = 0
    routine_followed = 0
    open_routine: list[dict[str, Any]] = []
    if user_id is not None and settings is not None:
        r_sum = list_daily_routine(conn, user_id=user_id, settings=settings, today_date=today_date)
        routine_total = r_sum.total_count
        routine_followed = r_sum.followed_count
        open_routine = [
            {
                "id": it.id,
                "title": it.title,
                "time_slot": it.time_slot,
                "duration_minutes": it.duration_minutes,
                "category": it.category,
                "status": it.today_status,
            }
            for it in r_sum.items
            if it.today_status != "followed"
        ]

    # When daily routine items exist, ask whether today's routine & list were followed or not.
    if routine_total > 0:
        if not open_routine and not unticked:
            total_combined = routine_followed + checklist.done_count
            title = (
                f"All {routine_followed} routine step(s) followed today."
                if checklist.total_count == 0
                else f"All {total_combined} routine & list items followed today."
            )
            payload: dict[str, Any] = {
                "kind": "all_done",
                "is_empty": False,
                "all_done": True,
                "actions": [],
                "items": [],
                "routine_items": [],
                "total_today_count": checklist.total_count + routine_total,
                "done_today_count": checklist.done_count + routine_followed,
            }
            return title, "Today's routine and checklist are completely followed.", payload

        open_names = [f"{r['time_slot']} {r['title']}" for r in open_routine] + [t.title for t in unticked]
        names = ", ".join(open_names[:5])
        extra = f", and {len(open_names) - 5} more" if len(open_names) > 5 else ""
        actions = [
            {"action": "all_done", "title": "Followed all"},
            {"action": "some_done", "title": "Some followed"},
            {"action": "not_yet", "title": "Not today"},
        ]
        payload = {
            "kind": "evening_checkin",
            "is_empty": False,
            "all_done": False,
            "actions": actions,
            "items": [
                {
                    "id": t.id,
                    "title": t.title,
                    "course_category": t.course_category,
                    "estimated_minutes": t.estimated_minutes,
                    "due_date": t.due_date,
                    "carried_over": t.carried_over,
                }
                for t in unticked
            ],
            "routine_items": open_routine,
            "total_today_count": checklist.total_count + routine_total,
            "done_today_count": checklist.done_count + routine_followed,
        }
        return "Did you follow today's routine?", f"{names}{extra}", payload

    # Legacy task-only check-in behavior when no daily routine items are defined
    if checklist.total_count > 0 and not unticked:
        title = f"All {checklist.done_count} done today."
        body = "Everything on today's list is finished."
        payload = {
            "kind": "all_done",
            "is_empty": False,
            "all_done": True,
            "actions": [],
            "items": [],
            "routine_items": [],
            "total_today_count": checklist.total_count,
            "done_today_count": checklist.done_count,
        }
        return title, body, payload

    if not unticked:
        title = "Nothing on today's list"
        body = "Nothing on your list yet. Tell me what you need to do tomorrow."
        payload = {
            "kind": "evening_checkin",
            "is_empty": True,
            "all_done": False,
            "actions": [{"action": "add_more", "title": "Add more"}],
            "items": [],
            "routine_items": [],
            "total_today_count": 0,
            "done_today_count": 0,
        }
        return title, body, payload

    names = ", ".join(t.title for t in unticked[:5])
    extra = f", and {len(unticked) - 5} more" if len(unticked) > 5 else ""
    actions = [
        {"action": "all_done", "title": "All done"},
        {"action": "some_done", "title": "Some done"},
        {"action": "not_yet", "title": "Not yet"},
    ]
    payload = {
        "kind": "evening_checkin",
        "is_empty": False,
        "all_done": False,
        "actions": actions,
        "items": [
            {
                "id": t.id,
                "title": t.title,
                "course_category": t.course_category,
                "estimated_minutes": t.estimated_minutes,
                "due_date": t.due_date,
                "carried_over": t.carried_over,
            }
            for t in unticked
        ],
        "routine_items": [],
        "total_today_count": checklist.total_count,
        "done_today_count": checklist.done_count,
    }
    return "Did you finish today's list?", f"{names}{extra}", payload


def _row_to_delivery(row: sqlite3.Row) -> NotificationDeliveryRead:
    keys = row.keys()
    raw_payload = row["payload_json"] if "payload_json" in keys else "{}"
    try:
        parsed_payload = json.loads(raw_payload or "{}")
        if not isinstance(parsed_payload, dict):
            parsed_payload = {}
    except json.JSONDecodeError:
        parsed_payload = {}

    return NotificationDeliveryRead(
        id=int(row["id"]),
        notification_type=row["notification_type"],
        title=str(row["title"]),
        body=str(row["body"]),
        status=row["status"],
        action_url=str(row["action_url"]) if "action_url" in keys else "/today",
        payload=parsed_payload,
        seen_at=row["seen_at"] if "seen_at" in keys else None,
        dismissed_at=row["dismissed_at"] if "dismissed_at" in keys else None,
        created_at=str(row["created_at"]),
    )


def _deliver_notification(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    notif_type: NotificationType,
    dedupe_key: str,
    title: str,
    body: str,
    url: str,
    payload_meta: dict[str, Any],
    settings: Settings,
    sender_fn: Any = webpush,
    force: bool = False,
) -> NotificationDeliveryRead | None:
    existing = conn.execute(
        "SELECT id FROM notification_deliveries WHERE dedupe_key = ?", (dedupe_key,)
    ).fetchone()
    if existing is not None:
        if not force:
            return None
        conn.execute("DELETE FROM notification_deliveries WHERE id = ?", (existing["id"],))

    subs = conn.execute(
        "SELECT endpoint, p256dh, auth FROM push_subscriptions WHERE user_id = ?",
        (user_id,),
    ).fetchall()

    if not subs:
        status = "in_app_only"
    else:
        status = "sent"
        if settings.vapid_public_key and settings.vapid_private_key:
            payload_json = json.dumps(
                {
                    "title": title,
                    "body": body,
                    "url": url,
                    "type": notif_type,
                    "tag": dedupe_key,
                    "actions": payload_meta.get("actions", []),
                    "data": {"url": url, "type": notif_type, **payload_meta},
                }
            )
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
                        conn.execute(
                            "DELETE FROM push_subscriptions WHERE endpoint = ?", (sub["endpoint"],)
                        )
                except (OSError, ValueError, RuntimeError):
                    continue
            if not any_ok:
                status = "in_app_only"

    now = _utc_now_iso()
    cur = conn.execute(
        """
        INSERT INTO notification_deliveries
            (user_id, notification_type, dedupe_key, title, body, status, action_url, payload_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            notif_type,
            dedupe_key,
            title,
            body,
            status,
            url,
            json.dumps(payload_meta),
            now,
        ),
    )
    row = conn.execute("SELECT * FROM notification_deliveries WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _row_to_delivery(row)


def evaluate_and_send_for_user(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    now_local: datetime,
    settings: Settings,
    sender_fn: Any = webpush,
    force_kinds: set[str] | None = None,
) -> list[NotificationDeliveryRead]:
    """Evaluate routine (7 AM / 10 PM) and reminder triggers for one user in their configured timezone."""
    user_row = conn.execute("SELECT id, name FROM users WHERE id = ?", (user_id,)).fetchone()
    user_name = str(user_row["name"]) if user_row else ""

    pref = conn.execute("SELECT * FROM user_settings WHERE user_id = ?", (user_id,)).fetchone()
    keys = pref.keys() if pref is not None else ()
    if pref is not None and int(pref["notifications_enabled"]) == 0 and not force_kinds:
        return []

    tz_name, user_tz = _resolve_tz(
        str(pref["routine_timezone"]) if pref and "routine_timezone" in keys else None,
        settings.timezone,
    )
    if now_local.tzinfo is None:
        local_dt = now_local.replace(tzinfo=user_tz)
    else:
        local_dt = now_local.astimezone(user_tz)

    quiet_start = str(pref["quiet_hours_start"]) if pref else "22:30"
    quiet_end = str(pref["quiet_hours_end"]) if pref else "07:00"
    morning_on = bool(int(pref["morning_plan_notify"])) if pref else True
    evening_on = bool(int(pref["evening_checkin_notify"])) if pref else True
    exam_on = bool(int(pref["exam_reminder_notify"])) if pref else True

    morning_hhmm = (
        str(pref["morning_plan_time"])
        if pref and "morning_plan_time" in keys
        else f"{settings.daily_plan_hour:02d}:{settings.daily_plan_minute:02d}"
    )
    evening_hhmm = (
        str(pref["evening_checkin_time"])
        if pref and "evening_checkin_time" in keys
        else "22:00"
    )
    m_t = _parse_hhmm(morning_hhmm)
    e_t = _parse_hhmm(evening_hhmm)

    today_date = local_dt.date()
    today_str = today_date.isoformat()
    hm = (local_dt.hour, local_dt.minute)
    force_set = force_kinds or set()

    candidates: list[tuple[NotificationType, str, str, str, str, dict[str, Any], bool]] = []

    if (morning_on and hm >= (m_t.hour, m_t.minute)) or "morning" in force_set:
        m_title, m_body, m_payload = _build_morning_message(
            conn, user_name=user_name, today_date=today_date, tz_name=tz_name, user_id=user_id, settings=settings
        )
        candidates.append(
            (
                "morning_plan",
                f"{user_id}:morning:{today_str}",
                m_title,
                m_body,
                "/today",
                m_payload,
                "morning" in force_set,
            )
        )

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
        due_dt = local_dt.replace(hour=due_hour, minute=due_minute, second=0, microsecond=0)
        delta_mins = (due_dt - local_dt).total_seconds() / 60.0
        if 0 < delta_mins <= 60:
            candidates.append(
                (
                    "task_due_1h",
                    f"{user_id}:task1h:{t['id']}:{today_str}",
                    "Task due in 1 hour",
                    f"'{t['title']}' is due around {due_hour:02d}:{due_minute:02d}.",
                    "/tasks",
                    {"kind": "task_due_1h", "task_id": int(t["id"])},
                    False,
                )
            )

    if (evening_on and hm >= (e_t.hour, e_t.minute)) or "evening" in force_set:
        e_title, e_body, e_payload = _build_evening_message(
            conn, today_date=today_date, tz_name=tz_name, user_id=user_id, settings=settings
        )
        candidates.append(
            (
                "evening_checkin",
                f"{user_id}:evening:{today_str}",
                e_title,
                e_body,
                "/today",
                e_payload,
                "evening" in force_set,
            )
        )

    if exam_on:
        in_3_days = (today_date + timedelta(days=3)).isoformat()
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
                    {"kind": "exam_3_days", "assessment_id": int(ex["id"])},
                    False,
                )
            )

    if not candidates:
        return []

    if is_within_quiet_hours(local_dt, quiet_start, quiet_end) and not force_set:
        results: list[NotificationDeliveryRead] = []
        now_iso = _utc_now_iso()
        for notif_type, dedupe_key, title, body, url, payload_meta, _force in candidates:
            if conn.execute("SELECT 1 FROM notification_deliveries WHERE dedupe_key = ?", (dedupe_key,)).fetchone():
                continue
            cur = conn.execute(
                """
                INSERT INTO notification_deliveries
                    (user_id, notification_type, dedupe_key, title, body, status, action_url, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, 'skipped_quiet_hours', ?, ?, ?)
                """,
                (user_id, notif_type, dedupe_key, title, body, url, json.dumps(payload_meta), now_iso),
            )
            row = conn.execute("SELECT * FROM notification_deliveries WHERE id = ?", (cur.lastrowid,)).fetchone()
            results.append(_row_to_delivery(row))
        return results

    sent: list[NotificationDeliveryRead] = []
    for notif_type, dedupe_key, title, body, url, payload_meta, is_forced in candidates:
        res = _deliver_notification(
            conn,
            user_id=user_id,
            notif_type=notif_type,
            dedupe_key=dedupe_key,
            title=title,
            body=body,
            url=url,
            payload_meta=payload_meta,
            settings=settings,
            sender_fn=sender_fn,
            force=is_forced,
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
    """Evaluate due routine & reminder notifications across all users (with or without push subs)."""
    user_rows = conn.execute("SELECT id FROM users ORDER BY id ASC").fetchall()
    all_results: list[NotificationDeliveryRead] = []
    for r in user_rows:
        all_results.extend(
            evaluate_and_send_for_user(
                conn, user_id=int(r["id"]), now_local=now_local, settings=settings
            )
        )
    return all_results


def get_in_app_notification_center(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    settings: Settings,
    now_local: datetime | None = None,
) -> InAppNotificationCenterRead:
    """Return live 7 AM / 10 PM in-app cards (even when push is blocked) plus notification history."""
    routine = get_routine_settings(conn, user_id, settings)
    tz_name, user_tz = _resolve_tz(routine.routine_timezone, settings.timezone)
    current = (
        now_local.astimezone(user_tz)
        if (now_local and now_local.tzinfo)
        else (now_local.replace(tzinfo=user_tz) if now_local else datetime.now(user_tz))
    )

    evaluate_and_send_for_user(conn, user_id=user_id, now_local=current, settings=settings)

    today_date = current.date()
    today_str = today_date.isoformat()
    user_row = conn.execute("SELECT name FROM users WHERE id = ?", (user_id,)).fetchone()
    user_name = str(user_row["name"]) if user_row else ""

    morning_row = conn.execute(
        "SELECT * FROM notification_deliveries WHERE dedupe_key = ?",
        (f"{user_id}:morning:{today_str}",),
    ).fetchone()
    morning_card: InAppRoutineCard | None = None
    if morning_row is not None and morning_row["dismissed_at"] is None:
        m_title, m_body, m_payload = _build_morning_message(
            conn, user_name=user_name, today_date=today_date, tz_name=tz_name, user_id=user_id, settings=settings
        )
        morning_card = InAppRoutineCard(
            notification_id=int(morning_row["id"]),
            kind="morning_plan",
            title=m_title,
            body=m_body,
            actions=[RoutineActionButton(**a) for a in m_payload.get("actions", [])],
            items=[EveningRoutineTaskRef(**it) for it in m_payload.get("items", [])],
            routine_items=[RoutineHabitRef(**rt) for rt in m_payload.get("routine_items", [])],
            is_empty=bool(m_payload.get("is_empty", False)),
            all_done=bool(m_payload.get("all_done", False)),
            total_today_count=int(m_payload.get("total_today_count", 0)),
            done_today_count=int(m_payload.get("done_today_count", 0)),
            created_at=str(morning_row["created_at"]),
        )

    evening_row = conn.execute(
        "SELECT * FROM notification_deliveries WHERE dedupe_key = ?",
        (f"{user_id}:evening:{today_str}",),
    ).fetchone()
    evening_card: InAppRoutineCard | None = None
    if evening_row is not None and evening_row["dismissed_at"] is None:
        e_title, e_body, e_payload = _build_evening_message(
            conn, today_date=today_date, tz_name=tz_name, user_id=user_id, settings=settings
        )
        kind = "all_done" if e_payload.get("all_done") else "evening_checkin"
        evening_card = InAppRoutineCard(
            notification_id=int(evening_row["id"]),
            kind=kind,
            title=e_title,
            body=e_body,
            actions=[RoutineActionButton(**a) for a in e_payload.get("actions", [])],
            items=[EveningRoutineTaskRef(**it) for it in e_payload.get("items", [])],
            routine_items=[RoutineHabitRef(**rt) for rt in e_payload.get("routine_items", [])],
            is_empty=bool(e_payload.get("is_empty", False)),
            all_done=bool(e_payload.get("all_done", False)),
            total_today_count=int(e_payload.get("total_today_count", 0)),
            done_today_count=int(e_payload.get("done_today_count", 0)),
            created_at=str(evening_row["created_at"]),
        )

    feed_rows = conn.execute(
        """
        SELECT * FROM notification_deliveries
        WHERE user_id = ?
        ORDER BY id DESC
        LIMIT 30
        """,
        (user_id,),
    ).fetchall()
    feed = [_row_to_delivery(r) for r in feed_rows]
    unseen_count = sum(1 for item in feed if item.seen_at is None)

    return InAppNotificationCenterRead(
        routine_date=today_str,
        timezone=tz_name,
        morning_plan_time=routine.morning_plan_time,
        evening_checkin_time=routine.evening_checkin_time,
        unseen_count=unseen_count,
        morning_card=morning_card,
        evening_card=evening_card,
        feed=feed,
    )


def mark_notifications_seen(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    notification_ids: list[int] | None = None,
) -> int:
    now = _utc_now_iso()
    if notification_ids:
        placeholders = ",".join("?" for _ in notification_ids)
        cur = conn.execute(
            f"""
            UPDATE notification_deliveries
            SET seen_at = COALESCE(seen_at, ?)
            WHERE user_id = ? AND id IN ({placeholders})
            """,
            (now, user_id, *notification_ids),
        )
    else:
        cur = conn.execute(
            """
            UPDATE notification_deliveries
            SET seen_at = COALESCE(seen_at, ?)
            WHERE user_id = ? AND seen_at IS NULL
            """,
            (now, user_id),
        )
    return int(cur.rowcount)


def dismiss_notification(conn: sqlite3.Connection, *, user_id: int, notification_id: int) -> None:
    now = _utc_now_iso()
    cur = conn.execute(
        """
        UPDATE notification_deliveries
        SET dismissed_at = COALESCE(dismissed_at, ?),
            seen_at = COALESCE(seen_at, ?)
        WHERE user_id = ? AND id = ?
        """,
        (now, now, user_id, notification_id),
    )
    if cur.rowcount == 0:
        raise NotFoundError(f"Notification {notification_id} not found.")


def handle_evening_routine_action(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    payload: EveningRoutineActionRequest,
    settings: Settings,
) -> EveningRoutineActionResponse:
    """Process 10 PM check-in responses ('all_done', 'some_done', 'not_yet') with automatic carry-over."""
    routine = get_routine_settings(conn, user_id, settings)
    tz_name, user_tz = _resolve_tz(routine.routine_timezone, settings.timezone)
    ref_date = (
        date.fromisoformat(payload.routine_date[:10])
        if payload.routine_date
        else datetime.now(user_tz).date()
    )
    today_str = ref_date.isoformat()
    tomorrow = ref_date + timedelta(days=1)
    tomorrow_str = tomorrow.isoformat()
    now = _utc_now_iso()

    checklist = tasks_service.list_today_checklist(conn, today_date=ref_date, timezone_name=tz_name)
    unticked = [t for t in checklist.tasks if t.status != "completed"]
    unticked_ids = {t.id for t in unticked}

    r_summary = list_daily_routine(conn, user_id=user_id, settings=settings, today_date=ref_date)
    open_routine = [r for r in r_summary.items if r.today_status != "followed"]
    open_routine_ids = {r.id for r in open_routine}

    completed_now = 0
    followed_routine_now = 0
    carried_titles: list[str] = []

    if payload.mode == "all_done":
        for t in unticked:
            tasks_service.update_task(conn, t.id, TaskUpdate(status="completed"))
            completed_now += 1
        for r in open_routine:
            toggle_daily_routine_log(
                conn,
                user_id=user_id,
                item_id=r.id,
                payload=DailyRoutineToggleRequest(status="followed", log_date=today_str),
                settings=settings,
            )
            followed_routine_now += 1
        total_done = checklist.done_count + completed_now
        summary_msg = (
            f"Followed {r_summary.followed_count + followed_routine_now} routine step(s) and completed {total_done} task(s) today."
            if r_summary.total_count > 0
            else f"All {total_done} done today."
        )
        reflection = "All followed & done" if r_summary.total_count > 0 else "All done"
    elif payload.mode == "some_done":
        done_ids = {int(tid) for tid in payload.completed_task_ids if int(tid) in unticked_ids}
        for tid in done_ids:
            tasks_service.update_task(conn, tid, TaskUpdate(status="completed"))
            completed_now += 1

        followed_r_ids = {int(rid) for rid in payload.followed_routine_ids if int(rid) in open_routine_ids}
        for r in open_routine:
            if r.id in followed_r_ids:
                toggle_daily_routine_log(
                    conn,
                    user_id=user_id,
                    item_id=r.id,
                    payload=DailyRoutineToggleRequest(status="followed", log_date=today_str),
                    settings=settings,
                )
                followed_routine_now += 1
            else:
                toggle_daily_routine_log(
                    conn,
                    user_id=user_id,
                    item_id=r.id,
                    payload=DailyRoutineToggleRequest(status="skipped", reason="Not followed today", log_date=today_str),
                    settings=settings,
                )

        remaining = [t for t in unticked if t.id not in done_ids]
        for t in remaining:
            carried_titles.append(t.title)
            conn.execute(
                """
                UPDATE tasks
                SET carried_over_from = COALESCE(carried_over_from, due_date, ?),
                    due_date = ?,
                    status = 'pending',
                    carried_over = 1,
                    slip_count = slip_count + 1,
                    last_slipped_at = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (today_str, tomorrow_str, now, now, t.id),
            )
        summary_msg = (
            f"Marked {completed_now} task(s) done, {followed_routine_now} routine step(s) followed, and carried over {len(carried_titles)} task(s) to {tomorrow_str}."
            if (r_summary.total_count > 0 or carried_titles)
            else f"Marked {completed_now} done. Everything on today's list is finished."
        )
        reflection = payload.custom_note.strip() or payload.reason.strip() or f"Completed {completed_now} task(s), {followed_routine_now} routine step(s)"
    else:
        reason_text = payload.custom_note.strip() or payload.reason.strip() or "Not finished yet"
        for r in open_routine:
            toggle_daily_routine_log(
                conn,
                user_id=user_id,
                item_id=r.id,
                payload=DailyRoutineToggleRequest(status="skipped", reason=reason_text, log_date=today_str),
                settings=settings,
            )
        for t in unticked:
            carried_titles.append(t.title)
            conn.execute(
                """
                UPDATE tasks
                SET carried_over_from = COALESCE(carried_over_from, due_date, ?),
                    due_date = ?,
                    status = 'pending',
                    carried_over = 1,
                    slip_count = slip_count + 1,
                    last_slipped_at = ?,
                    checkin_reason = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (today_str, tomorrow_str, now, reason_text, now, t.id),
            )
        summary_msg = (
            f"Carried over {len(carried_titles)} item(s) to {tomorrow_str} ({reason_text})."
            if carried_titles
            else f"Logged 10 PM routine check ({reason_text})."
        )
        reflection = reason_text

    remaining_json = json.dumps(
        [
            {
                "task_id": t.id,
                "title": t.title,
                "course_category": t.course_category,
                "priority": t.priority,
                "due_date": tomorrow_str,
                "estimated_minutes": t.estimated_minutes,
                "slip_count": t.slip_count + 1,
            }
            for t in unticked
            if t.title in carried_titles
        ]
    )
    conn.execute(
        """
        INSERT INTO daily_reviews (
            review_date, completed_count, incomplete_count, prompt_text,
            incomplete_tasks_json, user_reflection, status, created_at, reviewed_at
        )
        VALUES (?, ?, ?, ?, ?, ?, 'reviewed', ?, ?)
        ON CONFLICT(review_date) DO UPDATE SET
            completed_count = excluded.completed_count,
            incomplete_count = excluded.incomplete_count,
            incomplete_tasks_json = excluded.incomplete_tasks_json,
            user_reflection = excluded.user_reflection,
            status = 'reviewed',
            reviewed_at = excluded.reviewed_at
        """,
        (
            today_str,
            checklist.done_count + completed_now,
            len(carried_titles),
            summary_msg,
            remaining_json,
            reflection,
            now,
            now,
        ),
    )

    conn.execute(
        """
        UPDATE notification_deliveries
        SET dismissed_at = COALESCE(dismissed_at, ?),
            seen_at = COALESCE(seen_at, ?)
        WHERE dedupe_key = ?
        """,
        (now, now, f"{user_id}:evening:{today_str}"),
    )

    if carried_titles:
        preview = ", ".join(carried_titles[:5])
        if len(carried_titles) > 5:
            preview += f", and {len(carried_titles) - 5} more"
        conn.execute(
            """
            INSERT INTO notification_deliveries
                (user_id, notification_type, dedupe_key, title, body, status, action_url, payload_json, created_at)
            VALUES (?, 'carry_over', ?, ?, ?, 'in_app_only', '/tasks', ?, ?)
            ON CONFLICT(dedupe_key) DO UPDATE SET
                title = excluded.title,
                body = excluded.body,
                payload_json = excluded.payload_json,
                seen_at = NULL,
                created_at = excluded.created_at
            """,
            (
                user_id,
                f"{user_id}:carry_over:{tomorrow_str}",
                f"Carried over {len(carried_titles)} item(s) to tomorrow",
                f"{preview} ({reflection})",
                json.dumps({"titles": carried_titles, "reason": reflection}),
                now,
            ),
        )
    elif payload.mode == "all_done" or (checklist.total_count > 0 and completed_now > 0):
        conn.execute(
            """
            INSERT INTO notification_deliveries
                (user_id, notification_type, dedupe_key, title, body, status, action_url, payload_json, created_at)
            VALUES (?, 'all_done', ?, ?, ?, 'in_app_only', '/today', ?, ?)
            ON CONFLICT(dedupe_key) DO UPDATE SET
                title = excluded.title,
                body = excluded.body,
                payload_json = excluded.payload_json,
                seen_at = NULL,
                created_at = excluded.created_at
            """,
            (
                user_id,
                f"{user_id}:all_done:{today_str}",
                f"All {checklist.done_count + completed_now} done today.",
                "Everything on today's list is finished.",
                json.dumps({"completed_count": checklist.done_count + completed_now}),
                now,
            ),
        )

    return EveningRoutineActionResponse(
        mode=payload.mode,
        completed_count=completed_now,
        followed_routine_count=followed_routine_now,
        carried_over_count=len(carried_titles),
        carried_over_titles=carried_titles,
        message=summary_msg,
        next_due_date=tomorrow_str,
    )
