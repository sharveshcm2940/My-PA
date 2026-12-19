"""Tests for brain dump splitting, LLM repair/fallback, 7 AM / 10 PM routine notifications, carry-over, and in-app cards."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from pywebpush import WebPushException

from app.config import Settings, get_settings
from app.db import create_connection, db_session, init_db
from app.main import create_app
from app.routers import chat as chat_router
from app.services import auth_service, notification_service, scheduler_service


@pytest.fixture()
def routine_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "routine_test.db"
    monkeypatch.setenv("SENSEI_DB_PATH", str(db_file))
    monkeypatch.setenv("SCHEDULER_ENABLED", "false")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("JWT_SECRET", "routine-test-secret-key-at-least-32-chars")
    auth_service.login_rate_limiter.clear()
    get_settings.cache_clear()

    app = create_app()
    with TestClient(app) as client:
        csrf = client.get("/auth/csrf").json()["csrf_token"]
        signup = client.post(
            "/auth/signup",
            json={
                "email": "sharvesh.test@svce.ac.in",
                "name": "Sharvesh",
                "password": "StrongPassword!22",
            },
            headers={"X-CSRF-Token": csrf},
        )
        assert signup.status_code == 201
        csrf = signup.json()["csrf_token"]
        uid = signup.json()["user"]["id"]

        client.post(
            "/academics/courses",
            json={"code": "IT22609", "name": "Information Security", "credits": 3.0, "semester": 6},
        )
        client.post(
            "/academics/courses",
            json={"code": "IT22601", "name": "Machine Learning", "credits": 3.0, "semester": 6},
        )
        yield {"client": client, "csrf": csrf, "uid": uid, "db_file": db_file}

    get_settings.cache_clear()


@pytest.mark.parametrize(
    ("label", "dump_text", "expected_count", "must_contain_substrings", "expect_clarify"),
    [
        (
            "comma_and_example",
            "finish DBMS unit 3, solve 2 aptitude sets, fix resume, call Ravi about the project and revise OS",
            5,
            ["dbms", "aptitude", "resume", "ravi", "os"],
            False,
        ),
        (
            "long_sentence_no_commas",
            "Today I have to finish DBMS unit 3 then solve 2 aptitude sets and fix resume also call Ravi about the project and revise OS",
            5,
            ["dbms", "aptitude", "resume", "ravi", "os"],
            False,
        ),
        (
            "bullets_multiline",
            "- finish DBMS unit 3\n- solve 2 aptitude sets\n* fix resume\n• revise OS",
            4,
            ["dbms", "aptitude", "resume", "os"],
            False,
        ),
        (
            "numbered_inline",
            "1. Read IT22609 crypto notes 2. Code AES demo 3. Submit lab record",
            3,
            ["crypto", "aes", "record"],
            False,
        ),
        (
            "semicolons_and_checkboxes",
            "[ ] revise OS scheduling; [ ] solve SQL joins; [x] fix GitHub readme",
            3,
            ["scheduling", "sql", "github"],
            False,
        ),
        (
            "mixed_tanglish",
            "DBMS unit 3 mudikanum aprom 2 aptitude sets solve pannanum, resume fix pannanum, Ravi ku call pannanum and OS revise pannanum",
            5,
            ["dbms", "aptitude", "resume", "ravi", "os"],
            False,
        ),
        (
            "mixed_tamil_unicode_english",
            "DBMS unit 3 படிக்கணும், 2 aptitude sets solve பண்ணனும் மற்றும் OS revise பண்ணனும்",
            3,
            ["dbms", "aptitude", "os"],
            False,
        ),
        (
            "oxford_comma_list",
            "revise CN, call Ravi, and finish ML lab",
            3,
            ["cn", "ravi", "ml lab"],
            False,
        ),
        (
            "non_task_and_phrase_preserved",
            "Study Information Security Theory and Practices, solve SQL joins",
            2,
            ["theory and practices", "sql"],
            False,
        ),
        (
            "durations_and_course_tags",
            "study IT22601 unit 2 for 60 mins, call mom 15m",
            2,
            ["it22601", "mom"],
            False,
        ),
        (
            "duplicates_deduped",
            "fix resume, solve 2 aptitude sets, Fix Resume, solve 2 aptitude sets",
            2,
            ["resume", "aptitude"],
            False,
        ),
        (
            "empty_dump",
            "   ",
            0,
            [],
            True,
        ),
        (
            "vague_unclear_dump",
            "do stuff",
            0,
            [],
            True,
        ),
        (
            "vague_study_something",
            "maybe study something later",
            0,
            [],
            True,
        ),
        (
            "thirty_item_dump",
            ", ".join(f"solve coding problem {i}" for i in range(1, 31)),
            30,
            ["problem 1", "problem 15", "problem 30"],
            False,
        ),
    ],
)
def test_brain_dump_splitting_15_cases(
    routine_client,
    label: str,
    dump_text: str,
    expected_count: int,
    must_contain_substrings: list[str],
    expect_clarify: bool,
) -> None:
    client: TestClient = routine_client["client"]

    class OfflineOllama:
        async def chat_once(self, messages, **kwargs):
            raise OSError("offline")

    client.app.dependency_overrides[chat_router.get_ollama_client] = lambda: OfflineOllama()
    try:
        resp = client.post("/tasks/brain-dump/parse", json={"text": dump_text})
    finally:
        client.app.dependency_overrides.clear()

    assert resp.status_code == 200, f"Case {label} failed status"
    data = resp.json()
    assert data["needs_clarification"] is expect_clarify, f"Case {label}: clarify mismatch"
    items = data["items"]
    assert len(items) == expected_count, f"Case {label}: got {len(items)} items: {[i['title'] for i in items]}"

    if not expect_clarify:
        combined = " | ".join(it["title"].lower() for it in items)
        for token in must_contain_substrings:
            assert token in combined, f"Case {label}: missing token '{token}' in '{combined}'"
        for it in items:
            assert it["estimated_minutes"] >= 5
            assert it["due_date"]
            assert it["course_category"]


def test_brain_dump_llm_repair_fallback_and_anti_merge(routine_client) -> None:
    client: TestClient = routine_client["client"]

    # 1. Malformed first response -> repaired JSON succeeds cleanly
    class RepairThenOkOllama:
        def __init__(self) -> None:
            self.calls = 0

        async def chat_once(self, messages, **kwargs):
            self.calls += 1
            if self.calls == 1:
                return "{bad json not valid"
            return json.dumps(
                {
                    "needs_clarification": False,
                    "clarification_question": None,
                    "items": [
                        {
                            "title": "Finish DBMS unit 3",
                            "course_category": "DBMS",
                            "estimated_minutes": 45,
                            "due_date": "2026-12-19",
                            "priority": "high",
                        },
                        {
                            "title": "Revise OS",
                            "course_category": "OS",
                            "estimated_minutes": 30,
                            "due_date": "2026-12-19",
                            "priority": "medium",
                        },
                    ],
                }
            )

    repaired_mock = RepairThenOkOllama()
    client.app.dependency_overrides[chat_router.get_ollama_client] = lambda: repaired_mock
    try:
        r1 = client.post("/tasks/brain-dump/parse", json={"text": "finish DBMS unit 3, revise OS"})
    finally:
        client.app.dependency_overrides.clear()

    assert r1.status_code == 200
    assert repaired_mock.calls == 2
    assert r1.json()["source"] == "llm_repaired"
    assert len(r1.json()["items"]) == 2

    # 2. Malformed BOTH attempts -> falls back safely to deterministic rule-based splitter
    class AlwaysBrokenJsonOllama:
        def __init__(self) -> None:
            self.calls = 0

        async def chat_once(self, messages, **kwargs):
            self.calls += 1
            return "sorry here are your tasks without json [[[{"

    broken_mock = AlwaysBrokenJsonOllama()
    client.app.dependency_overrides[chat_router.get_ollama_client] = lambda: broken_mock
    try:
        r2 = client.post(
            "/tasks/brain-dump/parse",
            json={"text": "finish DBMS unit 3, solve 2 aptitude sets, fix resume, call Ravi and revise OS"},
        )
    finally:
        client.app.dependency_overrides.clear()

    assert r2.status_code == 200
    assert broken_mock.calls == 2
    assert r2.json()["source"] == "fallback"
    assert len(r2.json()["items"]) == 5

    # 3. LLM tries to merge items or invent extra items -> rejected cleanly in favor of rule-based split
    class MergingInventingOllama:
        async def chat_once(self, messages, **kwargs):
            return json.dumps(
                {
                    "needs_clarification": False,
                    "items": [
                        {
                            "title": "Finish DBMS and OS together",
                            "course_category": "DBMS",
                            "estimated_minutes": 60,
                            "priority": "medium",
                        },
                        {
                            "title": "Invented Quantum Computing Task",
                            "course_category": "general",
                            "estimated_minutes": 30,
                            "priority": "low",
                        },
                    ],
                }
            )

    client.app.dependency_overrides[chat_router.get_ollama_client] = lambda: MergingInventingOllama()
    try:
        r3 = client.post(
            "/tasks/brain-dump/parse",
            json={"text": "finish DBMS unit 3, solve 2 aptitude sets, revise OS"},
        )
    finally:
        client.app.dependency_overrides.clear()

    assert r3.status_code == 200
    assert r3.json()["source"] == "fallback"
    titles = [it["title"] for it in r3.json()["items"]]
    assert len(titles) == 3
    assert all("Quantum" not in t for t in titles)


def test_chat_brain_dump_shows_preview_before_saving_and_orders_today(routine_client) -> None:
    client: TestClient = routine_client["client"]

    class OfflineOllama:
        async def chat_once(self, messages, **kwargs):
            raise OSError("offline")

    client.app.dependency_overrides[chat_router.get_ollama_client] = lambda: OfflineOllama()
    events: list[dict] = []
    try:
        with client.stream(
            "POST",
            "/chat",
            json={
                "message": "finish DBMS unit 3, solve 2 aptitude sets, fix resume, call Ravi about the project and revise OS",
                "session_id": "dump-chat",
            },
        ) as resp:
            assert resp.status_code == 200
            for raw in resp.iter_lines():
                if raw.startswith("data: "):
                    events.append(json.loads(raw[6:]))
    finally:
        client.app.dependency_overrides.clear()

    draft_evts = [e for e in events if e.get("type") == "draft_checklist"]
    assert len(draft_evts) == 1
    draft_items = draft_evts[0]["draft"]["items"]
    assert len(draft_items) == 5

    # Must NOT be saved into tasks DB yet before clicking "Add all to today"
    assert len(client.get("/tasks").json()) == 0

    # Edit first item & add priorities, then confirm all
    draft_items[0]["title"] = "Finish DBMS unit 3 notes"
    draft_items[0]["priority"] = "urgent"
    draft_items[0]["estimated_minutes"] = 60
    draft_items[3]["priority"] = "high"
    draft_items[3]["estimated_minutes"] = 15

    confirm = client.post("/tasks/brain-dump/confirm", json={"items": draft_items})
    assert confirm.status_code == 201
    assert confirm.json()["count"] == 5

    # Today checklist ordered by priority (urgent -> high -> medium) and time estimate ascending
    today = client.get("/tasks/today").json()
    assert today["total_count"] == 5
    assert today["done_count"] == 0
    assert today["tasks"][0]["title"] == "Finish DBMS unit 3 notes"
    assert today["tasks"][1]["priority"] == "high"
    # Medium items sorted by shortest estimated_minutes first (30m before 45m)
    medium_mins = [t["estimated_minutes"] for t in today["tasks"] if t["priority"] == "medium"]
    assert medium_mins == sorted(medium_mins)


def test_routine_notifications_7am_10pm_restart_and_in_app_fallback(routine_client) -> None:
    client: TestClient = routine_client["client"]
    csrf: str = routine_client["csrf"]
    uid: int = routine_client["uid"]
    db_file: Path = routine_client["db_file"]
    ist = ZoneInfo("Asia/Kolkata")
    today_ist = datetime.now(ist).date()
    today_iso = today_ist.isoformat()

    # Verify default & editable routine settings
    r_get = client.get("/notifications/routine").json()
    assert r_get["morning_plan_time"] == "07:00"
    assert r_get["evening_checkin_time"] == "22:00"
    assert r_get["routine_timezone"] == "Asia/Kolkata"

    r_put = client.put(
        "/notifications/routine",
        json={"morning_plan_time": "07:00", "evening_checkin_time": "22:00", "routine_timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_put.status_code == 200

    # Add 7 tasks due today so morning notification caps at 5 + "and 2 more"
    for i in range(1, 8):
        client.post(
            "/tasks",
            json={
                "title": f"Task item {i}",
                "course_category": "study",
                "due_date": today_iso,
                "priority": "medium",
                "estimated_minutes": 20,
            },
        )

    settings = Settings(
        **{
            **get_settings().__dict__,
            "db_path": str(db_file),
            "vapid_public_key": "test-pub",
            "vapid_private_key": "test-priv",
        }
    )

    conn = create_connection(str(db_file))
    try:
        # Expired subscription (410 Gone) should be pruned and fall back to in_app_only
        notification_service.save_subscription(
            conn,
            uid,
            notification_service.PushSubscriptionRequest(
                endpoint="https://push.example.test/expired",
                keys={"p256dh": "BTestKey1234567890", "auth": "TestAuth12345"},
            ),
        )

        def failing_410_push(**kwargs):
            resp_obj = SimpleNamespace(status_code=410)
            raise WebPushException("Gone", response=resp_obj)

        morning_res = notification_service.evaluate_and_send_for_user(
            conn,
            user_id=uid,
            now_local=datetime(today_ist.year, today_ist.month, today_ist.day, 7, 1, tzinfo=ist),
            settings=settings,
            sender_fn=failing_410_push,
        )
        assert len(morning_res) == 1
        assert morning_res[0].notification_type == "morning_plan"
        assert morning_res[0].title == "Morning, Sharvesh. Here's today's list."
        assert "and 2 more" in morning_res[0].body
        assert morning_res[0].status == "in_app_only"
        assert notification_service.get_subscription_count(conn, uid) == 0

        # Restart / second evaluation at 07:05 MUST NOT duplicate morning_plan
        morning_dup = notification_service.evaluate_and_send_for_user(
            conn,
            user_id=uid,
            now_local=datetime(today_ist.year, today_ist.month, today_ist.day, 7, 5, tzinfo=ist),
            settings=settings,
        )
        assert morning_dup == []

        # Mark first 5 tasks done, leave 2 unticked -> 10 PM check lists ONLY the 2 unticked items
        all_tasks = client.get("/tasks").json()
        for t in all_tasks[:5]:
            conn.execute("UPDATE tasks SET status = 'completed', completed_at = ? WHERE id = ?", (datetime.now(UTC).isoformat(), t["id"]))
        conn.commit()

        evening_res = notification_service.evaluate_and_send_for_user(
            conn,
            user_id=uid,
            now_local=datetime(today_ist.year, today_ist.month, today_ist.day, 22, 1, tzinfo=ist),
            settings=settings,
        )
        ev_items = [r for r in evening_res if r.notification_type == "evening_checkin"]
        assert len(ev_items) == 1
        assert ev_items[0].title == "Did you finish today's list?"
        for done_t in all_tasks[:5]:
            assert done_t["title"] not in ev_items[0].body
        for open_t in all_tasks[5:]:
            assert open_t["title"] in ev_items[0].body

        # Now test empty 7 AM message on a day with no due/active tasks, & all-done 10 PM message
        prev_day = today_ist - timedelta(days=1)
        m_empty_title, m_empty_body, _ = notification_service._build_morning_message(
            conn, user_name="Sharvesh", today_date=prev_day, tz_name="Asia/Kolkata"
        )
        assert m_empty_title == "Morning, Sharvesh. Here's today's list."
        assert m_empty_body == "Nothing on your list yet. Tell me what you need to do today."

        # Finish remaining 2 tasks -> 10 PM check says "All 7 done today." and asks no question
        for t in all_tasks[5:]:
            conn.execute("UPDATE tasks SET status = 'completed', completed_at = ? WHERE id = ?", (datetime.now(UTC).isoformat(), t["id"]))
        conn.commit()

        e_done_title, _e_done_body, e_done_payload = notification_service._build_evening_message(
            conn, today_date=today_ist, tz_name="Asia/Kolkata"
        )
        assert e_done_title == "All 7 done today."
        assert e_done_payload["all_done"] is True
        assert e_done_payload["actions"] == []
    finally:
        conn.close()

    # In-app notification centre exposes live cards even with 0 push subscriptions (push blocked)
    center = client.get("/notifications/in-app").json()
    assert center["unseen_count"] >= 1
    assert center["morning_card"] is not None
    assert len(center["feed"]) >= 2

    seen_resp = client.post("/notifications/in-app/seen", headers={"X-CSRF-Token": csrf})
    assert seen_resp.status_code == 200
    assert client.get("/notifications/in-app").json()["unseen_count"] == 0


def test_10pm_actions_all_some_not_yet_carryover_and_streak(routine_client) -> None:
    client: TestClient = routine_client["client"]
    csrf: str = routine_client["csrf"]
    ist = ZoneInfo("Asia/Kolkata")
    today_ist = datetime.now(ist).date()
    today_iso = today_ist.isoformat()
    tomorrow_iso = (today_ist + timedelta(days=1)).isoformat()

    # Create 3 tasks today
    ids = []
    for title in ("DBMS Unit 3", "Aptitude Set", "Revise OS"):
        res = client.post(
            "/tasks",
            json={
                "title": title,
                "course_category": "study",
                "due_date": today_iso,
                "priority": "medium",
                "estimated_minutes": 30,
            },
        ).json()
        ids.append(res["id"])

    # 1. "Some done": complete first task, carry over 2 others to tomorrow marked carried_over
    r_some = client.post(
        "/notifications/routine/evening-response",
        json={"mode": "some_done", "completed_task_ids": [ids[0]], "routine_date": today_iso},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_some.status_code == 200
    some_body = r_some.json()
    assert some_body["completed_count"] == 1
    assert some_body["carried_over_count"] == 2
    assert some_body["next_due_date"] == tomorrow_iso

    t1 = client.get(f"/tasks/{ids[0]}").json()
    t2 = client.get(f"/tasks/{ids[1]}").json()
    t3 = client.get(f"/tasks/{ids[2]}").json()
    assert t1["status"] == "completed"
    assert t2["due_date"] == tomorrow_iso and t2["carried_over"] is True
    assert t3["due_date"] == tomorrow_iso and t3["carried_over"] is True

    # Streak updated to >= 1 day
    streak = client.get(f"/scheduler/streak?reference_date={today_iso}").json()
    assert streak["current_streak_days"] >= 1

    # 2. "Not yet" on tomorrow's tasks records reason chip and carries over to day+2
    day_after_iso = (today_ist + timedelta(days=2)).isoformat()
    r_not = client.post(
        "/notifications/routine/evening-response",
        json={"mode": "not_yet", "reason": "Ran out of time", "routine_date": tomorrow_iso},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_not.status_code == 200
    assert r_not.json()["carried_over_count"] == 2
    assert r_not.json()["next_due_date"] == day_after_iso

    t2_after = client.get(f"/tasks/{ids[1]}").json()
    assert t2_after["due_date"] == day_after_iso
    assert t2_after["carried_over"] is True
    assert t2_after["checkin_reason"] == "Ran out of time"

    # 3. "All done" on day+2 marks remaining tasks completed in one tap
    r_all = client.post(
        "/notifications/routine/evening-response",
        json={"mode": "all_done", "routine_date": day_after_iso},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_all.status_code == 200
    assert r_all.json()["completed_count"] == 2
    assert client.get(f"/tasks/{ids[1]}").json()["status"] == "completed"
    assert client.get(f"/tasks/{ids[2]}").json()["status"] == "completed"


def test_midnight_rollover_marks_carried_over_without_duplicates(tmp_path: Path) -> None:
    db_file = tmp_path / "carryover_rollover.db"
    init_db(str(db_file))
    with db_session(str(db_file)) as conn:
        conn.execute(
            """
            INSERT INTO users (email, name, password_hash, email_verified, created_at, updated_at)
            VALUES ('rollover@svce.ac.in', 'Sharvesh', 'x', 1, '2026-12-18T00:00:00Z', '2026-12-18T00:00:00Z')
            """
        )
        conn.execute(
            """
            INSERT INTO tasks (title, course_category, due_date, priority, estimated_minutes, status, recurrence, notes, created_at, updated_at)
            VALUES ('Unfinished Dec 18 task', 'study', '2026-12-18', 'high', 30, 'pending', 'none', '', '2026-12-18T09:00:00Z', '2026-12-18T09:00:00Z')
            """
        )

    with db_session(str(db_file)) as conn:
        res1 = scheduler_service.ensure_daily_rollover(conn, current_date=date(2026, 12, 19))
        assert res1["carried_over_count"] == 1
        # Running rollover a second time on Dec 19 must be idempotent (0 additional carry-overs or dup alerts)
        res2 = scheduler_service.ensure_daily_rollover(conn, current_date=date(2026, 12, 19))
        assert res2["carried_over_count"] == 0

        row = conn.execute("SELECT due_date, carried_over, carried_over_from, slip_count FROM tasks WHERE title = 'Unfinished Dec 18 task'").fetchone()
        assert row["due_date"] == "2026-12-19"
        assert row["carried_over"] == 1
        assert row["carried_over_from"] == "2026-12-18"
        assert row["slip_count"] == 1

        alert_cnt = conn.execute("SELECT COUNT(*) FROM notification_deliveries WHERE notification_type = 'carry_over'").fetchone()[0]
        assert alert_cnt == 1


def test_daily_routine_maintenance_and_10pm_followed_check(routine_client) -> None:
    client: TestClient = routine_client["client"]
    csrf: str = routine_client["csrf"]
    uid: int = routine_client["uid"]
    db_file: Path = routine_client["db_file"]
    ist = ZoneInfo("Asia/Kolkata")
    today_ist = datetime.now(ist).date()
    today_iso = today_ist.isoformat()

    # Create two routine blocks + edit one
    r1 = client.post(
        "/notifications/routine/items",
        json={"title": "Morning Coding Drill", "time_slot": "07:30", "duration_minutes": 45, "category": "placement"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r1.status_code == 201
    r2 = client.post(
        "/notifications/routine/items",
        json={"title": "Night Subject Recap", "time_slot": "21:00", "duration_minutes": 30, "category": "revision"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r2.status_code == 201
    r1_id = r1.json()["id"]
    r2_id = r2.json()["id"]

    upd = client.patch(
        f"/notifications/routine/items/{r1_id}",
        json={"duration_minutes": 60},
        headers={"X-CSRF-Token": csrf},
    )
    assert upd.status_code == 200
    assert upd.json()["duration_minutes"] == 60

    # Mark first routine block followed today, leave second pending
    tog = client.post(
        f"/notifications/routine/today/{r1_id}/toggle",
        json={"status": "followed", "log_date": today_iso},
        headers={"X-CSRF-Token": csrf},
    )
    assert tog.status_code == 200
    assert tog.json()["followed_count"] == 1
    assert tog.json()["pending_count"] == 1
    assert tog.json()["adherence_percent"] == 50

    # At 10:00 PM IST, notification asks whether today's routine was followed, naming ONLY unfollowed item
    settings = Settings(
        **{
            **get_settings().__dict__,
            "db_path": str(db_file),
        }
    )
    conn = create_connection(str(db_file))
    try:
        ev = notification_service.evaluate_and_send_for_user(
            conn,
            user_id=uid,
            now_local=datetime(today_ist.year, today_ist.month, today_ist.day, 22, 1, tzinfo=ist),
            settings=settings,
        )
        ev_items = [x for x in ev if x.notification_type == "evening_checkin"]
        assert len(ev_items) == 1
        assert ev_items[0].title == "Did you follow today's routine?"
        assert "Night Subject Recap" in ev_items[0].body
        assert "Morning Coding Drill" not in ev_items[0].body
    finally:
        conn.close()

    # Tapping "Followed all" marks the unfollowed step followed too -> 100% adherence!
    resp = client.post(
        "/notifications/routine/evening-response",
        json={"mode": "all_done", "routine_date": today_iso},
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 200
    assert resp.json()["followed_routine_count"] == 1

    today_after = client.get(f"/notifications/routine/today?today_date={today_iso}").json()
    assert today_after["followed_count"] == 2
    assert today_after["adherence_percent"] == 100

    # Verify evening card payload flips to all-done confirmation without asking again
    conn2 = create_connection(str(db_file))
    try:
        e_title, _e_body, e_payload = notification_service._build_evening_message(
            conn2, today_date=today_ist, tz_name="Asia/Kolkata", user_id=uid, settings=settings
        )
        assert e_payload["all_done"] is True
        assert "2 routine step(s) followed today" in e_title
    finally:
        conn2.close()

    # Delete test item cleanly
    del_resp = client.delete(f"/notifications/routine/items/{r2_id}", headers={"X-CSRF-Token": csrf})
    assert del_resp.status_code == 204

