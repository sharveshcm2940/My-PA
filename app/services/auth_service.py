"""Authentication, Argon2/bcrypt password hashing, JWT refresh rotation with reuse detection, CSRF, rate limiting, and account lockout."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from threading import Lock

import bcrypt
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Request

from app.config import Settings
from app.exceptions import (
    AccountLockedError,
    ConflictError,
    ForbiddenError,
    RateLimitError,
    UnauthorizedError,
    ValidationDomainError,
)
from app.schemas.auth import SignupRequest, UserRead
from app.services.mailer_service import MailerService

_ARGON2 = PasswordHasher()

ACCESS_COOKIE_NAME = "sensei_access"
REFRESH_COOKIE_NAME = "sensei_refresh"
CSRF_COOKIE_NAME = "sensei_csrf"


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _utc_now_iso() -> str:
    return _utc_now().isoformat()


def _sha256_hex(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def hash_password(plain_password: str, *, use_bcrypt: bool = False) -> str:
    """Hash a password with Argon2id (or bcrypt when explicitly requested as fallback)."""
    if len(plain_password) < 8:
        raise ValidationDomainError("Password must be at least 8 characters long.")
    if use_bcrypt:
        return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    return _ARGON2.hash(plain_password)


def verify_password(plain_password: str, stored_hash: str) -> tuple[bool, bool]:
    """
    Verify a plain password against Argon2 or bcrypt hash.

    Returns (is_valid, needs_upgrade_to_argon2).
    """
    if not stored_hash:
        return False, False

    if stored_hash.startswith(("$2a$", "$2b$", "$2y$")):
        try:
            ok = bcrypt.checkpw(plain_password.encode("utf-8"), stored_hash.encode("utf-8"))
            return ok, ok
        except ValueError:
            return False, False

    try:
        ok = _ARGON2.verify(stored_hash, plain_password)
        return ok, _ARGON2.check_needs_rehash(stored_hash) if ok else False
    except (VerifyMismatchError, InvalidHashError):
        return False, False


class LoginRateLimiter:
    """Thread-safe sliding-window rate limiter for login attempts."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check_and_record(
        self,
        key: str,
        *,
        max_attempts: int,
        window_seconds: int,
        action_label: str = "login attempts",
    ) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= max_attempts:
                raise RateLimitError(
                    f"Too many {action_label}. Wait {window_seconds} seconds before trying again."
                )
            q.append(now)

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()


login_rate_limiter = LoginRateLimiter()
chat_rate_limiter = LoginRateLimiter()


def row_to_user(row: sqlite3.Row) -> UserRead:
    return UserRead(
        id=int(row["id"]),
        email=str(row["email"]),
        name=str(row["name"]),
        email_verified=bool(row["email_verified"]),
        college=str(row["college"]),
        year_of_study=str(row["year_of_study"]),
        current_cgpa=row["current_cgpa"],
        target_cgpa=row["target_cgpa"],
        weekly_free_hours=row["weekly_free_hours"],
        best_study_time=str(row["best_study_time"]),
        onboarding_completed=bool(row["onboarding_completed"]),
        created_at=str(row["created_at"]),
    )


def create_access_token(
    *,
    user_id: int,
    email: str,
    token_version: int,
    settings: Settings,
) -> str:
    now = _utc_now()
    exp = now + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": str(user_id),
        "email": email,
        "tv": token_version,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def create_refresh_token(
    *,
    user_id: int,
    token_version: int,
    family_id: str,
    jti: str,
    settings: Settings,
    expire_days: int | None = None,
) -> tuple[str, str]:
    now = _utc_now()
    days = expire_days if expire_days is not None else settings.refresh_token_expire_days
    exp = now + timedelta(days=days)
    payload = {
        "sub": str(user_id),
        "tv": token_version,
        "fid": family_id,
        "jti": jti,
        "type": "refresh",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    encoded = jwt.encode(payload, settings.jwt_secret, algorithm="HS256")
    return encoded, exp.isoformat()


def decode_token(token: str, settings: Settings, *, expected_type: str) -> dict[str, object]:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Your session expired. Please log in again.", code="session_expired") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError("Invalid authentication token.") from exc

    if payload.get("type") != expected_type:
        raise UnauthorizedError("Invalid token type.")
    return payload


def issue_session_tokens(
    conn: sqlite3.Connection,
    user_row: sqlite3.Row,
    settings: Settings,
    *,
    family_id: str | None = None,
    remember_me: bool = True,
) -> tuple[str, str, str]:
    """Create access JWT, refresh JWT (stored hashed in SQLite), and CSRF token."""
    user_id = int(user_row["id"])
    token_version = int(user_row["token_version"])
    fid = family_id or secrets.token_hex(16)
    jti = secrets.token_urlsafe(32)
    jti_hash = _sha256_hex(jti)

    refresh_days = settings.refresh_token_expire_days if remember_me else 1
    refresh_jwt, expires_at = create_refresh_token(
        user_id=user_id,
        token_version=token_version,
        family_id=fid,
        jti=jti,
        settings=settings,
        expire_days=refresh_days,
    )
    access_jwt = create_access_token(
        user_id=user_id,
        email=str(user_row["email"]),
        token_version=token_version,
        settings=settings,
    )
    conn.execute(
        """
        INSERT INTO refresh_tokens (user_id, jti_hash, family_id, expires_at, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, jti_hash, fid, expires_at, _utc_now_iso()),
    )
    csrf_token = secrets.token_urlsafe(24)
    return access_jwt, refresh_jwt, csrf_token


def signup_user(
    conn: sqlite3.Connection,
    payload: SignupRequest,
    settings: Settings,
    mailer: MailerService,
) -> tuple[sqlite3.Row, str]:
    email = payload.email.strip().lower()
    existing = conn.execute("SELECT id FROM users WHERE LOWER(email) = ?", (email,)).fetchone()
    if existing is not None:
        raise ConflictError("An account with this email already exists.")

    pw_hash = hash_password(payload.password)
    now = _utc_now_iso()
    cursor = conn.execute(
        """
        INSERT INTO users (email, name, password_hash, email_verified, created_at, updated_at)
        VALUES (?, ?, ?, 0, ?, ?)
        """,
        (email, payload.name.strip(), pw_hash, now, now),
    )
    user_id = int(cursor.lastrowid)
    conn.execute(
        """
        INSERT INTO onboarding_progress (user_id, current_step, step1_json, updated_at)
        VALUES (?, 1, ?, ?)
        """,
        (user_id, f'{{"name": "{payload.name.strip()}"}}', now),
    )

    raw_verify_token = create_single_use_token(conn, user_id, purpose="verify_email", ttl_minutes=60 * 24)
    verify_url = f"{settings.frontend_url}/verify-email?token={raw_verify_token}"
    mailer.send_mail(
        to_email=email,
        subject="Verify your Sensei email",
        body=f"Hi {payload.name.strip()},\n\nVerify your Sensei account using the link below (expires in 24 hours).",
        action_url=verify_url,
    )
    user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return user_row, raw_verify_token


def authenticate_user(
    conn: sqlite3.Connection,
    *,
    email: str,
    password: str,
    client_ip: str,
    settings: Settings,
) -> sqlite3.Row:
    norm_email = email.strip().lower()
    login_rate_limiter.check_and_record(
        f"{client_ip}:{norm_email}",
        max_attempts=settings.login_rate_limit_max,
        window_seconds=settings.login_rate_limit_window_seconds,
    )

    user = conn.execute("SELECT * FROM users WHERE LOWER(email) = ?", (norm_email,)).fetchone()
    if user is None:
        raise UnauthorizedError("Incorrect email or password.", code="invalid_credentials")

    now = _utc_now()
    if user["locked_until"]:
        locked_until = datetime.fromisoformat(str(user["locked_until"]))
        if locked_until > now:
            mins_left = max(1, int((locked_until - now).total_seconds() // 60) + 1)
            raise AccountLockedError(
                f"Account temporarily locked after repeated failed attempts. Try again in {mins_left} minute(s)."
            )

    ok, needs_upgrade = verify_password(password, str(user["password_hash"]))
    if not ok:
        attempts = int(user["failed_login_attempts"]) + 1
        if attempts >= settings.account_lockout_threshold:
            lock_until = (now + timedelta(minutes=settings.account_lockout_minutes)).isoformat()
            conn.execute(
                "UPDATE users SET failed_login_attempts = ?, locked_until = ?, updated_at = ? WHERE id = ?",
                (attempts, lock_until, now.isoformat(), user["id"]),
            )
            conn.commit()
            raise AccountLockedError(
                f"Account locked for {settings.account_lockout_minutes} minutes after {attempts} failed login attempts."
            )

        conn.execute(
            "UPDATE users SET failed_login_attempts = ?, updated_at = ? WHERE id = ?",
            (attempts, now.isoformat(), user["id"]),
        )
        conn.commit()
        raise UnauthorizedError("Incorrect email or password.", code="invalid_credentials")

    new_hash = hash_password(password) if needs_upgrade else str(user["password_hash"])
    conn.execute(
        """
        UPDATE users
        SET failed_login_attempts = 0, locked_until = NULL, password_hash = ?, updated_at = ?
        WHERE id = ?
        """,
        (new_hash, now.isoformat(), user["id"]),
    )
    return conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()


def rotate_refresh_session(
    conn: sqlite3.Connection,
    raw_refresh_token: str,
    settings: Settings,
) -> tuple[sqlite3.Row, str, str, str]:
    """Rotate a refresh token; revoke entire family if a revoked token is reused."""
    payload = decode_token(raw_refresh_token, settings, expected_type="refresh")
    user_id = int(str(payload["sub"]))
    jti = str(payload["jti"])
    jti_hash = _sha256_hex(jti)
    now_iso = _utc_now_iso()

    row = conn.execute("SELECT * FROM refresh_tokens WHERE jti_hash = ?", (jti_hash,)).fetchone()
    if row is None:
        raise UnauthorizedError("Refresh session not found.", code="session_invalid")

    if row["revoked_at"] is not None:
        # Reuse detected -> revoke entire token family immediately
        conn.execute(
            "UPDATE refresh_tokens SET revoked_at = ? WHERE family_id = ? AND revoked_at IS NULL",
            (now_iso, row["family_id"]),
        )
        conn.commit()
        raise UnauthorizedError(
            "Refresh token reuse detected. All sessions in this login family were revoked.",
            code="token_reuse_detected",
        )

    if datetime.fromisoformat(str(row["expires_at"])) <= _utc_now():
        raise UnauthorizedError("Refresh token expired. Please log in again.", code="session_expired")

    user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None or int(user["token_version"]) != int(payload.get("tv", -1)):
        raise UnauthorizedError("Session was invalidated. Please log in again.", code="session_revoked")

    access_jwt, new_refresh_jwt, csrf_token = issue_session_tokens(
        conn, user, settings, family_id=str(row["family_id"])
    )
    new_jti_hash = _sha256_hex(str(decode_token(new_refresh_jwt, settings, expected_type="refresh")["jti"]))
    conn.execute(
        "UPDATE refresh_tokens SET revoked_at = ?, replaced_by_jti_hash = ? WHERE id = ?",
        (now_iso, new_jti_hash, row["id"]),
    )
    return user, access_jwt, new_refresh_jwt, csrf_token


def logout_session(conn: sqlite3.Connection, raw_refresh_token: str | None, settings: Settings) -> None:
    if not raw_refresh_token:
        return
    try:
        payload = decode_token(raw_refresh_token, settings, expected_type="refresh")
    except UnauthorizedError:
        return
    jti_hash = _sha256_hex(str(payload.get("jti", "")))
    row = conn.execute("SELECT family_id FROM refresh_tokens WHERE jti_hash = ?", (jti_hash,)).fetchone()
    if row is not None:
        conn.execute(
            "UPDATE refresh_tokens SET revoked_at = ? WHERE family_id = ? AND revoked_at IS NULL",
            (_utc_now_iso(), row["family_id"]),
        )


def logout_all_devices(conn: sqlite3.Connection, user_id: int) -> None:
    now_iso = _utc_now_iso()
    conn.execute(
        "UPDATE users SET token_version = token_version + 1, updated_at = ? WHERE id = ?",
        (now_iso, user_id),
    )
    conn.execute(
        "UPDATE refresh_tokens SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
        (now_iso, user_id),
    )


def create_single_use_token(
    conn: sqlite3.Connection,
    user_id: int,
    *,
    purpose: str,
    ttl_minutes: int,
) -> str:
    raw = secrets.token_urlsafe(32)
    token_hash = _sha256_hex(raw)
    now = _utc_now()
    expires_at = (now + timedelta(minutes=ttl_minutes)).isoformat()
    conn.execute(
        """
        INSERT INTO auth_tokens (user_id, purpose, token_hash, expires_at, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, purpose, token_hash, expires_at, now.isoformat()),
    )
    return raw


def consume_single_use_token(
    conn: sqlite3.Connection,
    raw_token: str,
    *,
    purpose: str,
) -> int:
    token_hash = _sha256_hex(raw_token.strip())
    row = conn.execute(
        "SELECT * FROM auth_tokens WHERE token_hash = ? AND purpose = ?",
        (token_hash, purpose),
    ).fetchone()
    if row is None:
        raise ValidationDomainError("Invalid verification or reset token.")
    if row["used_at"] is not None:
        raise ValidationDomainError("This token has already been used.")
    if datetime.fromisoformat(str(row["expires_at"])) <= _utc_now():
        raise ValidationDomainError("This token has expired. Request a new one.")

    conn.execute(
        "UPDATE auth_tokens SET used_at = ? WHERE id = ?",
        (_utc_now_iso(), row["id"]),
    )
    return int(row["user_id"])


def verify_email_with_token(conn: sqlite3.Connection, raw_token: str) -> UserRead:
    user_id = consume_single_use_token(conn, raw_token, purpose="verify_email")
    conn.execute(
        "UPDATE users SET email_verified = 1, updated_at = ? WHERE id = ?",
        (_utc_now_iso(), user_id),
    )
    user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return row_to_user(user)


def request_password_reset(
    conn: sqlite3.Connection,
    email: str,
    settings: Settings,
    mailer: MailerService,
) -> str | None:
    norm_email = email.strip().lower()
    user = conn.execute("SELECT * FROM users WHERE LOWER(email) = ?", (norm_email,)).fetchone()
    if user is None:
        return None
    raw_token = create_single_use_token(conn, int(user["id"]), purpose="reset_password", ttl_minutes=30)
    reset_url = f"{settings.frontend_url}/reset-password?token={raw_token}"
    mailer.send_mail(
        to_email=norm_email,
        subject="Reset your Sensei password",
        body=f"Hi {user['name'] or 'there'},\n\nUse this single-use link to reset your password (expires in 30 minutes).",
        action_url=reset_url,
    )
    return raw_token


def reset_password_with_token(conn: sqlite3.Connection, raw_token: str, new_password: str) -> None:
    pw_hash = hash_password(new_password)
    user_id = consume_single_use_token(conn, raw_token, purpose="reset_password")
    now_iso = _utc_now_iso()
    conn.execute(
        """
        UPDATE users
        SET password_hash = ?, failed_login_attempts = 0, locked_until = NULL,
            token_version = token_version + 1, updated_at = ?
        WHERE id = ?
        """,
        (pw_hash, now_iso, user_id),
    )
    conn.execute(
        "UPDATE refresh_tokens SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
        (now_iso, user_id),
    )


def require_csrf(request: Request, settings: Settings) -> None:
    """Validate double-submit CSRF cookie vs X-CSRF-Token header on state-changing routes."""
    if not settings.csrf_enabled:
        return
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    header_token = request.headers.get("X-CSRF-Token")
    if not cookie_token or not header_token or not hmac.compare_digest(cookie_token, header_token):
        raise ForbiddenError("Invalid or missing CSRF token.", code="csrf_failed")


def get_current_user_row(
    request: Request,
    conn: sqlite3.Connection,
    settings: Settings,
) -> sqlite3.Row:
    token = request.cookies.get(ACCESS_COOKIE_NAME)
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header.removeprefix("Bearer ").strip()

    if not token:
        raise UnauthorizedError("Please log in to continue.", code="unauthenticated")

    payload = decode_token(token, settings, expected_type="access")
    user_id = int(str(payload["sub"]))
    user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None or int(user["token_version"]) != int(payload.get("tv", -1)):
        raise UnauthorizedError("Your session is no longer valid. Please log in again.", code="session_revoked")
    return user
