"""Tests for Phase 2 authentication, security controls, and resumable onboarding."""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.db import create_connection
from app.main import create_app
from app.services import auth_service


@pytest.fixture()
def auth_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "auth_sensei.db"
    mail_dir = tmp_path / "dev-mail"
    monkeypatch.setenv("SENSEI_DB_PATH", str(db_file))
    monkeypatch.setenv("DEV_MAIL_DIR", str(mail_dir))
    monkeypatch.setenv("MAILER_MODE", "dev")
    monkeypatch.setenv("SCHEDULER_ENABLED", "false")
    monkeypatch.setenv("OLLAMA_MODEL", "test-model")
    monkeypatch.setenv("OLLAMA_EMBED_MODEL", "test-embed")
    monkeypatch.setenv("JWT_SECRET", "test-phase2-secret-key-at-least-32-chars")
    monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "15")
    monkeypatch.setenv("REFRESH_TOKEN_EXPIRE_DAYS", "14")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("CSRF_ENABLED", "true")
    monkeypatch.setenv("LOGIN_RATE_LIMIT_MAX", "12")
    monkeypatch.setenv("LOGIN_RATE_LIMIT_WINDOW_SECONDS", "60")
    monkeypatch.setenv("ACCOUNT_LOCKOUT_THRESHOLD", "5")
    monkeypatch.setenv("ACCOUNT_LOCKOUT_MINUTES", "15")
    monkeypatch.setenv("GOOGLE_OAUTH_ENABLED", "false")
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)

    auth_service.login_rate_limiter.clear()
    get_settings.cache_clear()

    app = create_app()
    with TestClient(app) as test_client:
        yield {
            "client": test_client,
            "db_path": str(db_file),
            "mail_dir": mail_dir,
            "monkeypatch": monkeypatch,
        }

    auth_service.login_rate_limiter.clear()
    get_settings.cache_clear()


def _csrf_headers(client: TestClient) -> dict[str, str]:
    resp = client.get("/auth/csrf")
    assert resp.status_code == 200
    token = resp.json()["csrf_token"]
    return {"X-CSRF-Token": token}


def _extract_token_from_mail(mail_dir: Path, param: str = "token") -> str:
    files = sorted(mail_dir.glob("*.txt"))
    assert files, "Expected at least one dev-mail output file"
    content = files[-1].read_text(encoding="utf-8")
    match = re.search(rf"[?&]{param}=([A-Za-z0-9_\-]+)", content)
    assert match is not None, f"Could not find {param}=... in {content}"
    return match.group(1)


def test_argon2_and_bcrypt_hashing_and_auto_upgrade(auth_env: dict[str, object]) -> None:
    argon_hash = auth_service.hash_password("CampusNote!2026")
    assert argon_hash.startswith("$argon2")
    ok, needs_upgrade = auth_service.verify_password("CampusNote!2026", argon_hash)
    assert ok is True
    assert needs_upgrade is False

    bcrypt_hash = auth_service.hash_password("CampusNote!2026", use_bcrypt=True)
    assert bcrypt_hash.startswith("$2")
    ok_bc, needs_upgrade_bc = auth_service.verify_password("CampusNote!2026", bcrypt_hash)
    assert ok_bc is True
    assert needs_upgrade_bc is True

    wrong_ok, _ = auth_service.verify_password("WrongPass999", bcrypt_hash)
    assert wrong_ok is False

    # Confirm logging in with a legacy bcrypt hash upgrades it to Argon2id in SQLite
    client: TestClient = auth_env["client"]  # type: ignore[assignment]
    db_path: str = auth_env["db_path"]  # type: ignore[assignment]
    conn = create_connection(db_path)
    try:
        now = datetime.now(UTC).isoformat()
        conn.execute(
            """
            INSERT INTO users (email, name, password_hash, email_verified, created_at, updated_at)
            VALUES (?, ?, ?, 1, ?, ?)
            """,
            ("bcrypt.user@svce.ac.in", "Legacy User", bcrypt_hash, now, now),
        )
        conn.commit()
    finally:
        conn.close()

    headers = _csrf_headers(client)
    login_resp = client.post(
        "/auth/login",
        json={"email": "bcrypt.user@svce.ac.in", "password": "CampusNote!2026"},
        headers=headers,
    )
    assert login_resp.status_code == 200

    conn = create_connection(db_path)
    try:
        row = conn.execute(
            "SELECT password_hash FROM users WHERE email = ?", ("bcrypt.user@svce.ac.in",)
        ).fetchone()
        assert row is not None
        assert str(row["password_hash"]).startswith("$argon2")
    finally:
        conn.close()


def test_signup_csrf_and_email_verification_single_use_and_expiry(auth_env: dict[str, object]) -> None:
    client: TestClient = auth_env["client"]  # type: ignore[assignment]
    mail_dir: Path = auth_env["mail_dir"]  # type: ignore[assignment]
    db_path: str = auth_env["db_path"]  # type: ignore[assignment]

    # Missing CSRF rejected
    no_csrf = client.post(
        "/auth/signup",
        json={"email": "aakash@svce.ac.in", "name": "Aakash", "password": "StrongPassword!1"},
    )
    assert no_csrf.status_code == 403

    headers = _csrf_headers(client)
    signup_resp = client.post(
        "/auth/signup",
        json={"email": "aakash@svce.ac.in", "name": "Aakash", "password": "StrongPassword!1"},
        headers=headers,
    )
    assert signup_resp.status_code == 201
    body = signup_resp.json()
    assert body["user"]["email"] == "aakash@svce.ac.in"
    assert body["user"]["email_verified"] is False
    assert "sensei_access" in client.cookies
    assert "sensei_refresh" in client.cookies

    verify_token = _extract_token_from_mail(mail_dir)

    # First verify succeeds
    headers = {"X-CSRF-Token": body["csrf_token"]}
    verify_resp = client.post("/auth/verify-email", json={"token": verify_token}, headers=headers)
    assert verify_resp.status_code == 200
    assert verify_resp.json()["email_verified"] is True

    # Reusing same verification token fails
    reuse_resp = client.post("/auth/verify-email", json={"token": verify_token}, headers=headers)
    assert reuse_resp.status_code == 422

    # Expired verification token rejected
    conn = create_connection(db_path)
    try:
        row = conn.execute("SELECT id FROM users WHERE email = ?", ("aakash@svce.ac.in",)).fetchone()
        assert row is not None
        expired_raw = auth_service.create_single_use_token(
            conn, int(row["id"]), purpose="verify_email", ttl_minutes=10
        )
        past = (datetime.now(UTC) - timedelta(minutes=30)).isoformat()
        conn.execute(
            "UPDATE auth_tokens SET expires_at = ? WHERE user_id = ? AND used_at IS NULL",
            (past, row["id"]),
        )
        conn.commit()
    finally:
        conn.close()

    expired_resp = client.post("/auth/verify-email", json={"token": expired_raw}, headers=headers)
    assert expired_resp.status_code == 422


def test_refresh_token_rotation_and_reuse_detection(auth_env: dict[str, object]) -> None:
    client: TestClient = auth_env["client"]  # type: ignore[assignment]
    headers = _csrf_headers(client)
    signup = client.post(
        "/auth/signup",
        json={"email": "rotate@svce.ac.in", "name": "Rotate User", "password": "StrongPassword!1"},
        headers=headers,
    )
    assert signup.status_code == 201
    csrf = signup.json()["csrf_token"]
    old_refresh = client.cookies.get("sensei_refresh")
    assert old_refresh

    # Rotate once -> succeeds and issues a new refresh token
    refresh_resp = client.post("/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert refresh_resp.status_code == 200
    new_csrf = refresh_resp.json()["csrf_token"]
    new_refresh = client.cookies.get("sensei_refresh")
    assert new_refresh and new_refresh != old_refresh

    # Replay stolen old refresh token -> triggers reuse detection & revokes family
    client.cookies.set("sensei_refresh", old_refresh)
    reuse_resp = client.post("/auth/refresh", headers={"X-CSRF-Token": new_csrf})
    assert reuse_resp.status_code == 401
    assert reuse_resp.json()["error"]["code"] == "token_reuse_detected"

    # Now even the newer refresh token in that family is revoked
    client.cookies.set("sensei_refresh", new_refresh)
    after_revoke = client.post("/auth/refresh", headers={"X-CSRF-Token": new_csrf})
    assert after_revoke.status_code == 401
    assert after_revoke.json()["error"]["code"] == "token_reuse_detected"


def test_account_lockout_and_rate_limit(auth_env: dict[str, object]) -> None:
    client: TestClient = auth_env["client"]  # type: ignore[assignment]
    headers = _csrf_headers(client)
    signup = client.post(
        "/auth/signup",
        json={"email": "lockme@svce.ac.in", "name": "Lock User", "password": "StrongPassword!1"},
        headers=headers,
    )
    assert signup.status_code == 201
    csrf = signup.json()["csrf_token"]
    client.post("/auth/logout", headers={"X-CSRF-Token": csrf})

    csrf = _csrf_headers(client)["X-CSRF-Token"]
    for i in range(4):
        resp = client.post(
            "/auth/login",
            json={"email": "lockme@svce.ac.in", "password": f"WrongPass{i}!"},
            headers={"X-CSRF-Token": csrf},
        )
        assert resp.status_code == 401

    # 5th failed attempt locks account
    fifth = client.post(
        "/auth/login",
        json={"email": "lockme@svce.ac.in", "password": "WrongPassFinal!"},
        headers={"X-CSRF-Token": csrf},
    )
    assert fifth.status_code == 423
    assert fifth.json()["error"]["code"] == "account_locked"

    # Even the valid password is blocked while locked
    while_locked = client.post(
        "/auth/login",
        json={"email": "lockme@svce.ac.in", "password": "StrongPassword!1"},
        headers={"X-CSRF-Token": csrf},
    )
    assert while_locked.status_code == 423

    # Clear lock in DB and tighten rate limit to verify 429 rate limiting
    monkeypatch: pytest.MonkeyPatch = auth_env["monkeypatch"]  # type: ignore[assignment]
    monkeypatch.setenv("LOGIN_RATE_LIMIT_MAX", "3")
    get_settings.cache_clear()
    auth_service.login_rate_limiter.clear()

    rate_csrf = _csrf_headers(client)["X-CSRF-Token"]
    for _ in range(3):
        client.post(
            "/auth/login",
            json={"email": "nobody@svce.ac.in", "password": "WrongPassword!1"},
            headers={"X-CSRF-Token": rate_csrf},
        )
    limited = client.post(
        "/auth/login",
        json={"email": "nobody@svce.ac.in", "password": "WrongPassword!1"},
        headers={"X-CSRF-Token": rate_csrf},
    )
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "rate_limit_exceeded"


def test_reset_password_single_use_expired_and_logout_all_devices(auth_env: dict[str, object]) -> None:
    client: TestClient = auth_env["client"]  # type: ignore[assignment]
    mail_dir: Path = auth_env["mail_dir"]  # type: ignore[assignment]
    db_path: str = auth_env["db_path"]  # type: ignore[assignment]

    headers = _csrf_headers(client)
    signup = client.post(
        "/auth/signup",
        json={"email": "reset@svce.ac.in", "name": "Reset User", "password": "OldPassword!123"},
        headers=headers,
    )
    assert signup.status_code == 201
    csrf = signup.json()["csrf_token"]

    # Confirm authenticated right now
    assert client.get("/auth/me").status_code == 200

    # Logout all devices invalidates current access cookie immediately
    logout_all = client.post("/auth/logout-all-devices", headers={"X-CSRF-Token": csrf})
    assert logout_all.status_code == 200
    assert client.get("/auth/me").status_code == 401

    # Log back in, then test password reset flow
    csrf = _csrf_headers(client)["X-CSRF-Token"]
    login_resp = client.post(
        "/auth/login",
        json={"email": "reset@svce.ac.in", "password": "OldPassword!123"},
        headers={"X-CSRF-Token": csrf},
    )
    assert login_resp.status_code == 200
    old_access = client.cookies.get("sensei_access")
    assert old_access

    csrf = login_resp.json()["csrf_token"]
    forgot_resp = client.post(
        "/auth/forgot-password",
        json={"email": "reset@svce.ac.in"},
        headers={"X-CSRF-Token": csrf},
    )
    assert forgot_resp.status_code == 200
    reset_token = _extract_token_from_mail(mail_dir)

    # Reset password succeeds
    reset_ok = client.post(
        "/auth/reset-password",
        json={"token": reset_token, "new_password": "BrandNewPassword!99"},
        headers={"X-CSRF-Token": csrf},
    )
    assert reset_ok.status_code == 200

    # Reusing the reset token fails
    reset_again = client.post(
        "/auth/reset-password",
        json={"token": reset_token, "new_password": "AnotherPassword!99"},
        headers={"X-CSRF-Token": csrf},
    )
    assert reset_again.status_code == 422

    # Previous access cookie is invalidated due to token_version increment
    client.cookies.set("sensei_access", old_access)
    assert client.get("/auth/me").status_code == 401

    # Expired reset token fails cleanly
    conn: sqlite3.Connection = create_connection(db_path)
    try:
        user_row = conn.execute("SELECT id FROM users WHERE email = ?", ("reset@svce.ac.in",)).fetchone()
        assert user_row is not None
        expired_reset = auth_service.create_single_use_token(
            conn, int(user_row["id"]), purpose="reset_password", ttl_minutes=30
        )
        past = (datetime.now(UTC) - timedelta(minutes=90)).isoformat()
        conn.execute(
            "UPDATE auth_tokens SET expires_at = ? WHERE user_id = ? AND purpose = 'reset_password' AND used_at IS NULL",
            (past, user_row["id"]),
        )
        conn.commit()
    finally:
        conn.close()

    expired_resp = client.post(
        "/auth/reset-password",
        json={"token": expired_reset, "new_password": "NeverAccepted!99"},
        headers={"X-CSRF-Token": csrf},
    )
    assert expired_resp.status_code == 422

    # Can log in with new password
    csrf = _csrf_headers(client)["X-CSRF-Token"]
    final_login = client.post(
        "/auth/login",
        json={"email": "reset@svce.ac.in", "password": "BrandNewPassword!99"},
        headers={"X-CSRF-Token": csrf},
    )
    assert final_login.status_code == 200


def test_protected_routes_and_onboarding_save_and_resume(auth_env: dict[str, object]) -> None:
    client: TestClient = auth_env["client"]  # type: ignore[assignment]

    # Unauthenticated calls fail with 401
    assert client.get("/auth/me").status_code == 401
    assert client.get("/onboarding").status_code == 401

    # Google provider disabled when env keys missing
    providers = client.get("/auth/providers")
    assert providers.status_code == 200
    assert providers.json()["google_enabled"] is False

    # Signup and complete Steps 1 & 2, then simulate fresh login/resume
    headers = _csrf_headers(client)
    signup = client.post(
        "/auth/signup",
        json={"email": "student@svce.ac.in", "name": "Sharvesh", "password": "StrongPassword!1"},
        headers=headers,
    )
    assert signup.status_code == 201
    csrf = signup.json()["csrf_token"]

    step1 = client.put(
        "/onboarding/step/1",
        json={
            "name": "Sharvesh CM",
            "college": "Sri Venkateswara College of Engineering",
            "year_of_study": "3rd Year B.Tech IT",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert step1.status_code == 200
    assert step1.json()["current_step"] == 2
    assert step1.json()["completed_steps"] == [1]

    step2 = client.put(
        "/onboarding/step/2",
        json={
            "semester": 6,
            "courses": [
                {"code": "IT22601", "name": "Machine Learning Algorithms and Techniques", "credits": 3.0},
                {"code": "IT22602", "name": "Natural Language Processing and Understanding", "credits": 3.0},
            ],
            "grading_scale": [],
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert step2.status_code == 200
    assert step2.json()["current_step"] == 3
    assert step2.json()["completed_steps"] == [1, 2]

    # Logout & log back in -> verify onboarding state resumes cleanly at step 3
    client.post("/auth/logout", headers={"X-CSRF-Token": csrf})
    csrf = _csrf_headers(client)["X-CSRF-Token"]
    rel = client.post(
        "/auth/login",
        json={"email": "student@svce.ac.in", "password": "StrongPassword!1"},
        headers={"X-CSRF-Token": csrf},
    )
    assert rel.status_code == 200
    csrf = rel.json()["csrf_token"]

    resumed = client.get("/onboarding")
    assert resumed.status_code == 200
    r_data = resumed.json()
    assert r_data["current_step"] == 3
    assert r_data["completed_steps"] == [1, 2]
    assert r_data["step1"]["college"] == "Sri Venkateswara College of Engineering"
    assert len(r_data["step2"]["courses"]) == 2
    assert r_data["is_completed"] is False

    # Finish steps 3 & 4 and finalize onboarding
    step3 = client.put(
        "/onboarding/step/3",
        json={"completed_credits": 112.0, "current_cgpa": 7.1, "target_cgpa": 7.5},
        headers={"X-CSRF-Token": csrf},
    )
    assert step3.status_code == 200
    assert step3.json()["current_step"] == 4

    step4 = client.put(
        "/onboarding/step/4",
        json={
            "target_companies": ["Zoho", "Freshworks"],
            "target_role": "AI/ML & Full-Stack Developer",
            "placement_month": "March 2027",
            "weekly_free_hours": 24.0,
            "best_study_time": "morning",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert step4.status_code == 200
    assert step4.json()["completed_steps"] == [1, 2, 3, 4]

    finish = client.post("/onboarding/finish", headers={"X-CSRF-Token": csrf})
    assert finish.status_code == 200
    f_data = finish.json()
    assert f_data["user"]["onboarding_completed"] is True
    assert f_data["onboarding"]["is_completed"] is True
    assert f_data["generated_tasks_count"] >= 3
    assert f_data["first_day_plan_summary"]
