"""Authentication router: signup, login, refresh rotation, logout, reset/verify, CSRF, and optional Google OAuth."""

from __future__ import annotations

import secrets
import sqlite3
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import RedirectResponse

from app.config import Settings, get_settings
from app.db import get_db
from app.exceptions import SenseiError, UnauthorizedError, ValidationDomainError
from app.schemas.auth import (
    AuthMessageResponse,
    AuthProvidersResponse,
    AuthResponse,
    ForgotPasswordRequest,
    LoginRequest,
    ResetPasswordRequest,
    SignupRequest,
    UserRead,
    VerifyEmailRequest,
)
from app.services import auth_service
from app.services.mailer_service import MailerService

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    return request.client.host if request.client else "unknown"


def _set_auth_cookies(
    response: Response,
    *,
    access_jwt: str,
    refresh_jwt: str,
    csrf_token: str,
    settings: Settings,
    remember_me: bool = True,
) -> None:
    refresh_max_age = (settings.refresh_token_expire_days if remember_me else 1) * 86400
    response.set_cookie(
        key=auth_service.ACCESS_COOKIE_NAME,
        value=access_jwt,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.auth_cookie_samesite,  # type: ignore[arg-type]
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
    )
    response.set_cookie(
        key=auth_service.REFRESH_COOKIE_NAME,
        value=refresh_jwt,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.auth_cookie_samesite,  # type: ignore[arg-type]
        max_age=refresh_max_age,
        path="/",
    )
    response.set_cookie(
        key=auth_service.CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.auth_cookie_samesite,  # type: ignore[arg-type]
        max_age=refresh_max_age,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    for name in (
        auth_service.ACCESS_COOKIE_NAME,
        auth_service.REFRESH_COOKIE_NAME,
        auth_service.CSRF_COOKIE_NAME,
    ):
        response.delete_cookie(key=name, path="/")


def get_current_user(
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> sqlite3.Row:
    return auth_service.get_current_user_row(request, db, settings)


def get_optional_current_user(
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> sqlite3.Row | None:
    try:
        return auth_service.get_current_user_row(request, db, settings)
    except UnauthorizedError:
        return None


@router.get("/providers", response_model=AuthProvidersResponse)
def get_auth_providers(settings: Settings = Depends(get_settings)) -> AuthProvidersResponse:
    enabled = bool(
        settings.google_oauth_enabled and settings.google_client_id and settings.google_client_secret
    )
    return AuthProvidersResponse(
        google_enabled=enabled,
        google_client_id=settings.google_client_id if enabled else None,
    )


@router.get("/csrf")
def get_csrf_token(
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    token = request.cookies.get(auth_service.CSRF_COOKIE_NAME) or secrets.token_urlsafe(24)
    response.set_cookie(
        key=auth_service.CSRF_COOKIE_NAME,
        value=token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.auth_cookie_samesite,  # type: ignore[arg-type]
        max_age=86400 * 7,
        path="/",
    )
    return {"csrf_token": token}


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(
    payload: SignupRequest,
    request: Request,
    response: Response,
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    auth_service.require_csrf(request, settings)
    mailer = MailerService(settings)
    user_row, _ = auth_service.signup_user(db, payload, settings, mailer)
    access_jwt, refresh_jwt, csrf_token = auth_service.issue_session_tokens(
        db, user_row, settings, remember_me=True
    )
    _set_auth_cookies(
        response,
        access_jwt=access_jwt,
        refresh_jwt=refresh_jwt,
        csrf_token=csrf_token,
        settings=settings,
    )
    return AuthResponse(
        user=auth_service.row_to_user(user_row),
        csrf_token=csrf_token,
        access_expires_in_seconds=settings.access_token_expire_minutes * 60,
    )


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    auth_service.require_csrf(request, settings)
    user_row = auth_service.authenticate_user(
        db,
        email=payload.email,
        password=payload.password,
        client_ip=_client_ip(request),
        settings=settings,
    )
    access_jwt, refresh_jwt, csrf_token = auth_service.issue_session_tokens(
        db, user_row, settings, remember_me=payload.remember_me
    )
    _set_auth_cookies(
        response,
        access_jwt=access_jwt,
        refresh_jwt=refresh_jwt,
        csrf_token=csrf_token,
        settings=settings,
        remember_me=payload.remember_me,
    )
    return AuthResponse(
        user=auth_service.row_to_user(user_row),
        csrf_token=csrf_token,
        access_expires_in_seconds=settings.access_token_expire_minutes * 60,
    )


@router.post("/refresh", response_model=AuthResponse)
def refresh_tokens(
    request: Request,
    response: Response,
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    auth_service.require_csrf(request, settings)
    raw_refresh = request.cookies.get(auth_service.REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise UnauthorizedError("No refresh cookie found. Please log in again.", code="session_expired")
    user_row, access_jwt, new_refresh_jwt, csrf_token = auth_service.rotate_refresh_session(
        db, raw_refresh, settings
    )
    _set_auth_cookies(
        response,
        access_jwt=access_jwt,
        refresh_jwt=new_refresh_jwt,
        csrf_token=csrf_token,
        settings=settings,
    )
    return AuthResponse(
        user=auth_service.row_to_user(user_row),
        csrf_token=csrf_token,
        access_expires_in_seconds=settings.access_token_expire_minutes * 60,
    )


@router.post("/logout", response_model=AuthMessageResponse)
def logout(
    request: Request,
    response: Response,
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMessageResponse:
    auth_service.require_csrf(request, settings)
    auth_service.logout_session(db, request.cookies.get(auth_service.REFRESH_COOKIE_NAME), settings)
    _clear_auth_cookies(response)
    return AuthMessageResponse(message="Logged out.")


@router.post("/logout-all-devices", response_model=AuthMessageResponse)
def logout_all_devices(
    request: Request,
    response: Response,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMessageResponse:
    auth_service.require_csrf(request, settings)
    auth_service.logout_all_devices(db, int(user["id"]))
    _clear_auth_cookies(response)
    return AuthMessageResponse(message="Logged out across all devices.")


@router.get("/me", response_model=UserRead)
def get_me(user: sqlite3.Row = Depends(get_current_user)) -> UserRead:
    return auth_service.row_to_user(user)


@router.get("/session")
def get_session_state(
    request: Request,
    user: sqlite3.Row | None = Depends(get_optional_current_user),
) -> dict[str, object]:
    if user is not None:
        return {
            "authenticated": True,
            "needs_refresh": False,
            "user": auth_service.row_to_user(user).model_dump(),
        }
    has_refresh = bool(request.cookies.get(auth_service.REFRESH_COOKIE_NAME))
    return {"authenticated": False, "needs_refresh": has_refresh, "user": None}


@router.post("/forgot-password", response_model=AuthMessageResponse)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMessageResponse:
    auth_service.require_csrf(request, settings)
    mailer = MailerService(settings)
    auth_service.request_password_reset(db, payload.email, settings, mailer)
    return AuthMessageResponse(
        message="If an account matches that email, a reset link has been sent."
    )


@router.post("/reset-password", response_model=AuthMessageResponse)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMessageResponse:
    auth_service.require_csrf(request, settings)
    auth_service.reset_password_with_token(db, payload.token, payload.new_password)
    return AuthMessageResponse(message="Password updated. You can now log in with your new password.")


@router.post("/verify-email", response_model=UserRead)
def verify_email(
    payload: VerifyEmailRequest,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserRead:
    auth_service.require_csrf(request, settings)
    return auth_service.verify_email_with_token(db, payload.token)


@router.post("/resend-verification", response_model=AuthMessageResponse)
def resend_verification(
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMessageResponse:
    auth_service.require_csrf(request, settings)
    if int(user["email_verified"]) == 1:
        return AuthMessageResponse(message="Your email is already verified.")
    raw = auth_service.create_single_use_token(
        db, int(user["id"]), purpose="verify_email", ttl_minutes=60 * 24
    )
    verify_url = f"{settings.frontend_url}/verify-email?token={raw}"
    MailerService(settings).send_mail(
        to_email=str(user["email"]),
        subject="Verify your Sensei email",
        body="Use this single-use link to verify your email address.",
        action_url=verify_url,
    )
    return AuthMessageResponse(message="Verification link sent.")


@router.get("/google/login")
def google_login(settings: Settings = Depends(get_settings)) -> RedirectResponse:
    if not (settings.google_oauth_enabled and settings.google_client_id and settings.google_client_secret):
        raise SenseiError("Google sign-in is disabled.", code="google_disabled")

    params = urlencode(
        {
            "client_id": settings.google_client_id,
            "redirect_uri": settings.google_redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "access_type": "offline",
            "prompt": "select_account",
        }
    )
    return RedirectResponse(url=f"https://accounts.google.com/o/oauth2/v2/auth?{params}")


@router.get("/google/callback")
async def google_callback(
    code: str,
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RedirectResponse:
    if not (settings.google_oauth_enabled and settings.google_client_id and settings.google_client_secret):
        raise SenseiError("Google sign-in is disabled.", code="google_disabled")

    async with httpx.AsyncClient(timeout=15.0) as client:
        token_resp = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        if token_resp.status_code >= 400:
            raise ValidationDomainError("Google authentication failed while exchanging code.")
        access_token = token_resp.json().get("access_token")
        user_info = await client.get(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if user_info.status_code >= 400:
            raise ValidationDomainError("Could not read Google user profile.")
        profile = user_info.json()

    email = str(profile.get("email", "")).strip().lower()
    sub = str(profile.get("id", "")).strip()
    name = str(profile.get("name", "")).strip() or email.split("@")[0]
    if not email:
        raise ValidationDomainError("Google account did not provide an email address.")

    now = auth_service._utc_now_iso()
    existing = db.execute(
        "SELECT * FROM users WHERE google_sub = ? OR LOWER(email) = ?",
        (sub, email),
    ).fetchone()
    if existing is None:
        cursor = db.execute(
            """
            INSERT INTO users (email, name, password_hash, google_sub, email_verified, created_at, updated_at)
            VALUES (?, ?, '', ?, 1, ?, ?)
            """,
            (email, name, sub, now, now),
        )
        user_row = db.execute("SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone()
    else:
        db.execute(
            "UPDATE users SET google_sub = ?, email_verified = 1, updated_at = ? WHERE id = ?",
            (sub, now, existing["id"]),
        )
        user_row = db.execute("SELECT * FROM users WHERE id = ?", (existing["id"],)).fetchone()

    access_jwt, refresh_jwt, csrf_token = auth_service.issue_session_tokens(db, user_row, settings)
    dest = f"{settings.frontend_url}/onboarding" if int(user_row["onboarding_completed"]) == 0 else f"{settings.frontend_url}/today"
    redir = RedirectResponse(url=dest)
    _set_auth_cookies(
        redir,
        access_jwt=access_jwt,
        refresh_jwt=refresh_jwt,
        csrf_token=csrf_token,
        settings=settings,
    )
    return redir
