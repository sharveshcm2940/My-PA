"""Phase 4: study_sessions, user_settings, and roadmap checklist persistence

Revision ID: 0002_phase4_study_settings
Revises: 0001_phase2_auth_onboarding
Create Date: 2026-12-13
"""

from __future__ import annotations

from alembic import op

revision = "0002_phase4_study_settings"
down_revision = "0001_phase2_auth_onboarding"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS study_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
            topic_id INTEGER REFERENCES course_topics(id) ON DELETE SET NULL,
            duration_minutes INTEGER NOT NULL CHECK(duration_minutes > 0 AND duration_minutes <= 600),
            mode TEXT NOT NULL CHECK(mode IN ('pomodoro', 'revision', 'deep_work')) DEFAULT 'pomodoro',
            notes TEXT NOT NULL DEFAULT '',
            logged_at TEXT NOT NULL
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_study_sessions_course ON study_sessions(course_id, logged_at)"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS user_settings (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            theme TEXT NOT NULL CHECK(theme IN ('light', 'dark', 'system')) DEFAULT 'system',
            notifications_enabled INTEGER NOT NULL CHECK(notifications_enabled IN (0, 1)) DEFAULT 1,
            morning_plan_notify INTEGER NOT NULL CHECK(morning_plan_notify IN (0, 1)) DEFAULT 1,
            evening_checkin_notify INTEGER NOT NULL CHECK(evening_checkin_notify IN (0, 1)) DEFAULT 1,
            exam_reminder_notify INTEGER NOT NULL CHECK(exam_reminder_notify IN (0, 1)) DEFAULT 1,
            quiet_hours_start TEXT NOT NULL DEFAULT '22:30',
            quiet_hours_end TEXT NOT NULL DEFAULT '07:00',
            updated_at TEXT NOT NULL
        )
        """
    )
    conn = op.get_bind()
    cols = [r[1] for r in conn.exec_driver_sql("PRAGMA table_info(placement_roadmaps)").fetchall()]
    if cols and "completed_weeks_json" not in cols:
        op.execute(
            "ALTER TABLE placement_roadmaps ADD COLUMN completed_weeks_json TEXT NOT NULL DEFAULT '[]'"
        )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS user_settings")
    op.execute("DROP TABLE IF EXISTS study_sessions")
