"""Phase 5 tests: VAPID setup, quiet-hours push notifications, PWA artifacts, and full E2E user journey."""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.config import get_settings
from app.db import create_connection
from app.main import create_app
from app.routers import chat as chat_router
from app.services import auth_service, notification_service
from app.services.ollama_client import OllamaUnavailableError
from scripts.generate_vapid_keys import generate_vapid_pair


def test_vapid_key_generation_and_quiet_hours_logic(tmp_path: Path, monkeypatch) -> None:
    pub, priv = generate_vapid_pair()
    assert len(pub) >= 80
    assert len(priv) >= 40

    ist = ZoneInfo("Asia/Kolkata")
    # Overnight quiet window 22:30 -> 07:00
    assert notification_service.is_within_quiet_hours(datetime(2026, 12, 13, 23, 15, tzinfo=ist), "22:30", "07:00") is True
    assert notification_service.is_within_quiet_hours(datetime(2026, 12, 14, 6, 45, tzinfo=ist), "22:30", "07:00") is True
    assert notification_service.is_within_quiet_hours(datetime(2026, 12, 14, 7, 1, tzinfo=ist), "22:30", "07:00") is False
    assert notification_service.is_within_quiet_hours(datetime(2026, 12, 13, 21, 5, tzinfo=ist), "22:30", "07:00") is False
    # Same-day quiet window 13:00 -> 15:00
    assert notification_service.is_within_quiet_hours(datetime(2026, 12, 13, 14, 0, tzinfo=ist), "13:00", "15:00") is True
    assert notification_service.is_within_quiet_hours(datetime(2026, 12, 13, 15, 5, tzinfo=ist), "13:00", "15:00") is False


def test_push_subscriptions_quiet_hours_and_all_4_triggers(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "push_test.db"
    pub, priv = generate_vapid_pair()
    monkeypatch.setenv("SENSEI_DB_PATH", str(db_file))
    monkeypatch.setenv("SCHEDULER_ENABLED", "false")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("VAPID_PUBLIC_KEY", pub)
    monkeypatch.setenv("VAPID_PRIVATE_KEY", priv)
    monkeypatch.setenv("VAPID_SUBJECT", "mailto:test@localhost")
    auth_service.login_rate_limiter.clear()
    get_settings.cache_clear()

    app = create_app()
    with TestClient(app) as client:
        csrf = client.get("/auth/csrf").json()["csrf_token"]
        signup = client.post(
            "/auth/signup",
            json={"email": "push@svce.ac.in", "name": "Push Student", "password": "StrongPassword!5"},
            headers={"X-CSRF-Token": csrf},
        )
        assert signup.status_code == 201
        uid = signup.json()["user"]["id"]
        csrf = signup.json()["csrf_token"]

        vk = client.get("/notifications/vapid-public-key").json()
        assert vk["enabled"] is True
        assert vk["public_key"] == pub

        sub = client.post(
            "/notifications/subscribe",
            json={
                "endpoint": "https://push.example.test/sub/1",
                "keys": {"p256dh": "BTestKey1234567890", "auth": "TestAuth12345"},
            },
            headers={"X-CSRF-Token": csrf},
        )
        assert sub.status_code == 200
        assert sub.json()["subscribed"] is True

        # Configure quiet hours 22:30 -> 07:00
        client.patch(
            "/settings",
            json={"quiet_hours_start": "22:30", "quiet_hours_end": "07:00", "notifications_enabled": True},
            headers={"X-CSRF-Token": csrf},
        )

        # Create task due today @23:15 and exam in 3 days (2026-12-16)
        client.post(
            "/tasks",
            json={
                "title": "Submit ML lab",
                "course_category": "IT22601",
                "due_date": "2026-12-13",
                "priority": "urgent",
                "estimated_minutes": 30,
                "notes": "Deadline @23:15",
            },
        )
        c = client.post(
            "/academics/courses",
            json={"code": "IT22601", "name": "Machine Learning", "credits": 3.0, "semester": 6},
        ).json()
        client.post(
            "/academics/assessments",
            json={"course_id": c["id"], "title": "End Sem", "kind": "exam", "exam_date": "2026-12-16", "max_marks": 100.0, "weightage": 50.0},
        )

        sent_calls: list[dict[str, object]] = []

        def fake_webpush(**kwargs):
            sent_calls.append(kwargs)

        ist = ZoneInfo("Asia/Kolkata")
        conn = create_connection(str(db_file))
        try:
            # 22:45 IST is inside quiet hours -> notifications logged as skipped_quiet_hours, NOT pushed!
            quiet_results = notification_service.evaluate_and_send_for_user(
                conn,
                user_id=uid,
                now_local=datetime(2026, 12, 13, 22, 45, tzinfo=ist),
                settings=get_settings(),
                sender_fn=fake_webpush,
            )
            assert len(quiet_results) >= 3
            assert all(r.status == "skipped_quiet_hours" for r in quiet_results)
            assert len(sent_calls) == 0

            # Clear quiet logs to test active send at 22:20 IST (outside 22:30..07:00, within 1h of 23:15)
            conn.execute("DELETE FROM notification_deliveries")
            active_results = notification_service.evaluate_and_send_for_user(
                conn,
                user_id=uid,
                now_local=datetime(2026, 12, 13, 22, 20, tzinfo=ist),
                settings=get_settings(),
                sender_fn=fake_webpush,
            )
            types = {r.notification_type for r in active_results}
            assert {"morning_plan", "task_due_1h", "evening_checkin", "exam_3_days"} <= types
            assert all(r.status == "sent" for r in active_results)
            assert len(sent_calls) == len(active_results)
        finally:
            conn.close()

        # Unsubscribe cleanly
        unsub = client.post("/notifications/unsubscribe", json={}, headers={"X-CSRF-Token": csrf})
        assert unsub.status_code == 200
        assert client.get("/notifications/status").json()["subscribed"] is False

    get_settings.cache_clear()


def test_phase5_e2e_journey_and_pwa_dist_artifacts(tmp_path: Path, monkeypatch) -> None:
    """Verify complete E2E journey across auth, onboarding, tasks, chat, marks, companies, and PWA build."""
    db_file = tmp_path / "e2e.db"
    mail_dir = tmp_path / "dev-mail"
    monkeypatch.setenv("SENSEI_DB_PATH", str(db_file))
    monkeypatch.setenv("DEV_MAIL_DIR", str(mail_dir))
    monkeypatch.setenv("SCHEDULER_ENABLED", "false")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("JWT_SECRET", "e2e-test-secret-key-at-least-32-chars")
    auth_service.login_rate_limiter.clear()
    get_settings.cache_clear()

    # Check PWA compiled artifacts exist from Vite build
    dist_dir = Path(__file__).resolve().parent.parent / "web" / "dist"
    assert (dist_dir / "manifest.webmanifest").exists()
    manifest = json.loads((dist_dir / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert manifest["name"] == "Sensei — Campus Notebook"
    assert manifest["short_name"] == "Sensei"
    assert manifest["display"] == "standalone"
    assert manifest["orientation"] == "portrait"
    assert len(manifest["shortcuts"]) == 3
    assert any(i.get("purpose") == "maskable" for i in manifest["icons"])
    assert (dist_dir / "sw.js").exists()
    assert (dist_dir / "offline.html").exists()
    assert (dist_dir / "icons" / "icon-192.png").exists()
    assert (dist_dir / "icons" / "icon-512.png").exists()
    assert (dist_dir / "icons" / "icon-maskable-512.png").exists()
    assert (dist_dir / "icons" / "apple-touch-icon.png").exists()

    app = create_app()
    with TestClient(app) as client:
        # 1. Sign up
        csrf = client.get("/auth/csrf").json()["csrf_token"]
        signup = client.post(
            "/auth/signup",
            json={"email": "e2e@svce.ac.in", "name": "Aakash", "password": "StrongPassword!99"},
            headers={"X-CSRF-Token": csrf},
        )
        assert signup.status_code == 201
        csrf = signup.json()["csrf_token"]

        # 2. Verify email from dev-mail
        mail_txt = max(mail_dir.glob("*.txt")).read_text(encoding="utf-8")
        tok = re.search(r"token=([A-Za-z0-9_\-]+)", mail_txt).group(1)
        assert client.post("/auth/verify-email", json={"token": tok}, headers={"X-CSRF-Token": csrf}).json()["email_verified"] is True

        # 3. Finish 4-step onboarding
        assert client.put("/onboarding/step/1", json={"name": "Aakash", "college": "SVCE", "year_of_study": "3rd Year IT"}, headers={"X-CSRF-Token": csrf}).status_code == 200
        assert client.put(
            "/onboarding/step/2",
            json={"semester": 6, "courses": [{"code": "IT22601", "name": "Machine Learning", "credits": 3.0}], "grading_scale": []},
            headers={"X-CSRF-Token": csrf},
        ).status_code == 200
        assert client.put("/onboarding/step/3", json={"completed_credits": 112.0, "current_cgpa": 7.1, "target_cgpa": 7.6}, headers={"X-CSRF-Token": csrf}).status_code == 200
        assert client.put(
            "/onboarding/step/4",
            json={"target_companies": ["Zoho"], "target_role": "Full-Stack Developer", "placement_month": "March 2027", "weekly_free_hours": 24.0, "best_study_time": "morning"},
            headers={"X-CSRF-Token": csrf},
        ).status_code == 200
        finish = client.post("/onboarding/finish", headers={"X-CSRF-Token": csrf}).json()
        assert finish["onboarding"]["is_completed"] is True

        # 4. Get weekly review & plan
        assert client.get("/scheduler/weekly-review").status_code == 200

        # 5. Add and complete a task
        task = client.post(
            "/tasks",
            json={"title": "Implement binary search", "course_category": "placement", "due_date": date.today().isoformat(), "priority": "high", "estimated_minutes": 40},
        ).json()
        done = client.patch(f"/tasks/{task['id']}", json={"status": "completed"}).json()
        assert done["status"] == "completed"

        # 6. Chat with Sensei (verified context)
        captured: list[dict[str, str]] = []

        class MockOllama:
            async def embed(self, text: str) -> list[float]:
                raise OllamaUnavailableError("offline")

            async def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
                captured.extend(messages)

                async def _g() -> AsyncIterator[str]:
                    yield "Keep going, Aakash."

                return _g()

        client.app.dependency_overrides[chat_router.get_ollama_client] = lambda: MockOllama()
        try:
            with client.stream("POST", "/chat", json={"message": "What should I do now?", "session_id": "e2e"}):
                pass
        finally:
            client.app.dependency_overrides.clear()
        assert "Aakash" in captured[0]["content"]
        assert "IT22601" in captured[0]["content"]

        # 7. Enter marks & 8. Use exam calculator
        ml_id = client.get("/academics/courses").json()[0]["id"]
        client.post(
            "/academics/assessments",
            json={"course_id": ml_id, "title": "Internal 1", "kind": "midterm", "marks_obtained": 20.0, "max_marks": 50.0, "weightage": 50.0},
        )
        client.post(
            "/academics/assessments",
            json={"course_id": ml_id, "title": "End Sem", "kind": "exam", "exam_date": (date.today() + timedelta(days=30)).isoformat(), "max_marks": 100.0, "weightage": 50.0},
        )
        calc = client.post("/academics/cgpa/endsem-targets", json={"semester": 6, "target_sgpa": 7.0}).json()
        assert calc["is_feasible"] is True
        assert calc["courses"][0]["needed_endsem_marks"] == 80.0

        # 9. Add a company & check cutoff warning
        comp = client.post(
            "/placement/companies",
            json={"company_name": "Freshworks", "role": "SDE", "status": "applied", "min_cgpa": 7.5},
        ).json()
        assert comp["meets_cutoff"] is False
        assert "Cutoff warning" in comp["cutoff_warning"]

    get_settings.cache_clear()
