"""Phase 2: auth users, refresh tokens, verification/reset tokens, and onboarding progress

Revision ID: 0001_phase2_auth_onboarding
Revises:
Create Date: 2026-12-13
"""

from __future__ import annotations

from alembic import op

revision = "0001_phase2_auth_onboarding"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL DEFAULT '',
            password_hash TEXT NOT NULL DEFAULT '',
            google_sub TEXT UNIQUE,
            email_verified INTEGER NOT NULL CHECK(email_verified IN (0, 1)) DEFAULT 0,
            failed_login_attempts INTEGER NOT NULL DEFAULT 0,
            locked_until TEXT,
            token_version INTEGER NOT NULL DEFAULT 1,
            college TEXT NOT NULL DEFAULT '',
            year_of_study TEXT NOT NULL DEFAULT '',
            current_cgpa REAL,
            target_cgpa REAL,
            weekly_free_hours REAL,
            best_study_time TEXT NOT NULL DEFAULT 'morning',
            onboarding_completed INTEGER NOT NULL CHECK(onboarding_completed IN (0, 1)) DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS refresh_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            jti_hash TEXT NOT NULL UNIQUE,
            family_id TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            revoked_at TEXT,
            replaced_by_jti_hash TEXT,
            created_at TEXT NOT NULL
        );
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user ON refresh_tokens(user_id, family_id);"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS auth_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            purpose TEXT NOT NULL CHECK(purpose IN ('verify_email', 'reset_password')),
            token_hash TEXT NOT NULL UNIQUE,
            expires_at TEXT NOT NULL,
            used_at TEXT,
            created_at TEXT NOT NULL
        );
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS onboarding_progress (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            current_step INTEGER NOT NULL CHECK(current_step >= 1 AND current_step <= 4) DEFAULT 1,
            completed_steps_json TEXT NOT NULL DEFAULT '[]',
            step1_json TEXT NOT NULL DEFAULT '{}',
            step2_json TEXT NOT NULL DEFAULT '{}',
            step3_json TEXT NOT NULL DEFAULT '{}',
            step4_json TEXT NOT NULL DEFAULT '{}',
            is_completed INTEGER NOT NULL CHECK(is_completed IN (0, 1)) DEFAULT 0,
            updated_at TEXT NOT NULL
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS onboarding_progress;")
    op.execute("DROP TABLE IF EXISTS auth_tokens;")
    op.execute("DROP TABLE IF EXISTS refresh_tokens;")
    op.execute("DROP TABLE IF EXISTS users;")
