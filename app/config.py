"""Application settings loaded from environment variables and .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(value: str | None, default: int, min_val: int, max_val: int) -> int:
    if value is None or not value.strip():
        return default
    parsed = int(value.strip())
    if parsed < min_val or parsed > max_val:
        raise ValueError(f"Setting value {parsed} out of bounds [{min_val}, {max_val}]")
    return parsed


def _parse_float(value: str | None, default: float, min_val: float) -> float:
    if value is None or not value.strip():
        return default
    parsed = float(value.strip())
    if parsed < min_val:
        raise ValueError(f"Setting value {parsed} must be >= {min_val}")
    return parsed


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings for the Sensei backend."""

    app_name: str
    db_path: str
    system_prompt_path: Path
    ollama_base_url: str
    ollama_model: str
    ollama_embed_model: str
    ollama_timeout_seconds: float
    timezone: str
    scheduler_enabled: bool
    daily_plan_hour: int
    daily_plan_minute: int
    daily_review_hour: int
    daily_review_minute: int
    daily_study_budget_minutes: int
    memory_top_k: int
    frontend_url: str = "http://127.0.0.1:5173"
    jwt_secret: str = "dev-sensei-secret-key-change-me"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 14
    cookie_secure: bool = False
    auth_cookie_samesite: str = "lax"
    csrf_enabled: bool = True
    login_rate_limit_max: int = 10
    login_rate_limit_window_seconds: int = 60
    account_lockout_threshold: int = 5
    account_lockout_minutes: int = 15
    mailer_mode: str = "dev"
    dev_mail_dir: Path = BASE_DIR / "dev-mail"
    mailer_from: str = "sensei@localhost"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True
    google_oauth_enabled: bool = False
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://127.0.0.1:8000/auth/google/callback"
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:sensei@localhost"
    ollama_keep_alive: str = "24h"
    ollama_num_ctx: int = 4096
    ollama_temperature: float = 0.2
    ollama_top_p: float = 0.85
    ollama_num_predict: int = 400
    ollama_fast_model: str = ""
    ollama_deep_model: str = ""
    ollama_chat_num_predict: int = 400
    ollama_quiz_num_predict: int = 600
    ollama_plan_num_predict: int = 500
    ollama_deep_num_predict: int = 600
    ollama_flash_attention: bool = True
    ollama_kv_cache_type: str = "q8_0"
    chat_rate_limit_max: int = 30
    chat_rate_limit_window_seconds: int = 60


def _resolve_path(raw: str | None, default_rel: str) -> Path:
    target = Path(raw.strip()) if raw and raw.strip() else Path(default_rel)
    if target.is_absolute():
        return target
    return BASE_DIR / target


def load_settings() -> Settings:
    """Load settings fresh from environment and .env file."""
    load_dotenv(BASE_DIR / ".env", override=False)

    raw_db = os.getenv("SENSEI_DB_PATH", "data/sensei.db").strip()
    if raw_db == ":memory:":
        db_path = ":memory:"
    else:
        db_file = _resolve_path(raw_db, "data/sensei.db")
        db_path = str(db_file)

    samesite = (os.getenv("AUTH_COOKIE_SAMESITE", "lax").strip() or "lax").lower()
    if samesite not in {"lax", "strict", "none"}:
        samesite = "lax"

    mailer_mode = (os.getenv("MAILER_MODE", "dev").strip() or "dev").lower()
    if mailer_mode not in {"dev", "smtp"}:
        mailer_mode = "dev"

    return Settings(
        app_name=os.getenv("APP_NAME", "Sensei Study Assistant").strip() or "Sensei Study Assistant",
        db_path=db_path,
        system_prompt_path=_resolve_path(os.getenv("SYSTEM_PROMPT_PATH"), "prompts/system.txt"),
        frontend_url=os.getenv("FRONTEND_URL", "http://127.0.0.1:5173").strip().rstrip("/"),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").strip().rstrip("/"),
        ollama_model=os.getenv("OLLAMA_MODEL", "llama3.2").strip() or "llama3.2",
        ollama_embed_model=os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text").strip() or "nomic-embed-text",
        ollama_timeout_seconds=_parse_float(os.getenv("OLLAMA_TIMEOUT_SECONDS"), 120.0, 1.0),
        timezone=os.getenv("TIMEZONE", "Asia/Kolkata").strip() or "Asia/Kolkata",
        scheduler_enabled=_parse_bool(os.getenv("SCHEDULER_ENABLED"), True),
        daily_plan_hour=_parse_int(os.getenv("DAILY_PLAN_HOUR"), 7, 0, 23),
        daily_plan_minute=_parse_int(os.getenv("DAILY_PLAN_MINUTE"), 0, 0, 59),
        daily_review_hour=_parse_int(os.getenv("DAILY_REVIEW_HOUR"), 21, 0, 23),
        daily_review_minute=_parse_int(os.getenv("DAILY_REVIEW_MINUTE"), 0, 0, 59),
        daily_study_budget_minutes=_parse_int(os.getenv("DAILY_STUDY_BUDGET_MINUTES"), 240, 15, 960),
        memory_top_k=_parse_int(os.getenv("MEMORY_TOP_K"), 3, 1, 25),
        jwt_secret=os.getenv("JWT_SECRET", "dev-sensei-secret-key-change-me").strip() or "dev-sensei-secret-key-change-me",
        access_token_expire_minutes=_parse_int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES"), 15, 1, 1440),
        refresh_token_expire_days=_parse_int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS"), 14, 1, 90),
        cookie_secure=_parse_bool(os.getenv("COOKIE_SECURE"), False),
        auth_cookie_samesite=samesite,
        csrf_enabled=_parse_bool(os.getenv("CSRF_ENABLED"), True),
        login_rate_limit_max=_parse_int(os.getenv("LOGIN_RATE_LIMIT_MAX"), 10, 1, 1000),
        login_rate_limit_window_seconds=_parse_int(os.getenv("LOGIN_RATE_LIMIT_WINDOW_SECONDS"), 60, 1, 3600),
        account_lockout_threshold=_parse_int(os.getenv("ACCOUNT_LOCKOUT_THRESHOLD"), 5, 1, 20),
        account_lockout_minutes=_parse_int(os.getenv("ACCOUNT_LOCKOUT_MINUTES"), 15, 1, 1440),
        mailer_mode=mailer_mode,
        dev_mail_dir=_resolve_path(os.getenv("DEV_MAIL_DIR"), "dev-mail"),
        mailer_from=os.getenv("MAILER_FROM", "sensei@localhost").strip() or "sensei@localhost",
        smtp_host=os.getenv("SMTP_HOST", "").strip(),
        smtp_port=_parse_int(os.getenv("SMTP_PORT"), 587, 1, 65535),
        smtp_user=os.getenv("SMTP_USER", "").strip(),
        smtp_password=os.getenv("SMTP_PASSWORD", "").strip(),
        smtp_use_tls=_parse_bool(os.getenv("SMTP_USE_TLS"), True),
        google_oauth_enabled=_parse_bool(os.getenv("GOOGLE_OAUTH_ENABLED"), False),
        google_client_id=os.getenv("GOOGLE_CLIENT_ID", "").strip(),
        google_client_secret=os.getenv("GOOGLE_CLIENT_SECRET", "").strip(),
        google_redirect_uri=os.getenv("GOOGLE_REDIRECT_URI", "http://127.0.0.1:8000/auth/google/callback").strip(),
        vapid_public_key=os.getenv("VAPID_PUBLIC_KEY", "").strip(),
        vapid_private_key=os.getenv("VAPID_PRIVATE_KEY", "").strip(),
        vapid_subject=os.getenv("VAPID_SUBJECT", "mailto:sensei@localhost").strip() or "mailto:sensei@localhost",
        ollama_keep_alive=os.getenv("OLLAMA_KEEP_ALIVE", "24h").strip() or "24h",
        ollama_num_ctx=_parse_int(os.getenv("OLLAMA_NUM_CTX"), 4096, 512, 32768),
        ollama_temperature=_parse_float(os.getenv("OLLAMA_TEMPERATURE"), 0.2, 0.0),
        ollama_top_p=_parse_float(os.getenv("OLLAMA_TOP_P"), 0.85, 0.05),
        ollama_num_predict=_parse_int(os.getenv("OLLAMA_NUM_PREDICT"), 400, 64, 4096),
        ollama_fast_model=(
            os.getenv("OLLAMA_FAST_MODEL", "").strip()
            or os.getenv("OLLAMA_MODEL", "llama3.2").strip()
            or "llama3.2"
        ),
        ollama_deep_model=(
            os.getenv("OLLAMA_DEEP_MODEL", "").strip()
            or os.getenv("OLLAMA_MODEL", "llama3.2").strip()
            or "llama3.2"
        ),
        ollama_chat_num_predict=_parse_int(os.getenv("OLLAMA_CHAT_NUM_PREDICT"), 400, 64, 4096),
        ollama_quiz_num_predict=_parse_int(os.getenv("OLLAMA_QUIZ_NUM_PREDICT"), 600, 64, 4096),
        ollama_plan_num_predict=_parse_int(os.getenv("OLLAMA_PLAN_NUM_PREDICT"), 500, 64, 4096),
        ollama_deep_num_predict=_parse_int(os.getenv("OLLAMA_DEEP_NUM_PREDICT"), 600, 64, 4096),
        ollama_flash_attention=_parse_bool(os.getenv("OLLAMA_FLASH_ATTENTION"), True),
        ollama_kv_cache_type=os.getenv("OLLAMA_KV_CACHE_TYPE", "q8_0").strip() or "q8_0",
        chat_rate_limit_max=_parse_int(os.getenv("CHAT_RATE_LIMIT_MAX"), 30, 1, 1000),
        chat_rate_limit_window_seconds=_parse_int(os.getenv("CHAT_RATE_LIMIT_WINDOW_SECONDS"), 60, 1, 3600),
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings instance for FastAPI dependencies."""
    return load_settings()
