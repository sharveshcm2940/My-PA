"""Add brain dump carry-over task metadata and 7 AM / 10 PM routine notification support

Revision ID: 0005_brain_dump_and_routine
Revises: 0004_user_scope_memory_chat
Create Date: 2026-12-19
"""

from __future__ import annotations

from alembic import op

revision = "0005_brain_dump_and_routine"
down_revision = "0004_user_scope_memory_chat"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE tasks ADD COLUMN carried_over INTEGER NOT NULL DEFAULT 0")
    op.execute("ALTER TABLE tasks ADD COLUMN carried_over_from TEXT")
    op.execute("ALTER TABLE tasks ADD COLUMN checkin_reason TEXT NOT NULL DEFAULT ''")

    op.execute("ALTER TABLE user_settings ADD COLUMN routine_timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata'")
    op.execute("ALTER TABLE user_settings ADD COLUMN morning_plan_time TEXT NOT NULL DEFAULT '07:00'")
    op.execute("ALTER TABLE user_settings ADD COLUMN evening_checkin_time TEXT NOT NULL DEFAULT '22:00'")

    op.execute(
        """
        CREATE TABLE notification_deliveries_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            notification_type TEXT NOT NULL CHECK(notification_type IN ('morning_plan', 'task_due_1h', 'evening_checkin', 'exam_3_days', 'carry_over', 'all_done')),
            dedupe_key TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('sent', 'in_app_only', 'skipped_quiet_hours', 'failed')) DEFAULT 'sent',
            action_url TEXT NOT NULL DEFAULT '/today',
            payload_json TEXT NOT NULL DEFAULT '{}',
            seen_at TEXT,
            dismissed_at TEXT,
            created_at TEXT NOT NULL
        )
        """
    )
    op.execute(
        """
        INSERT INTO notification_deliveries_new (id, user_id, notification_type, dedupe_key, title, body, status, created_at)
        SELECT id, user_id, notification_type, dedupe_key, title, body, status, created_at FROM notification_deliveries
        """
    )
    op.execute("DROP TABLE notification_deliveries")
    op.execute("ALTER TABLE notification_deliveries_new RENAME TO notification_deliveries")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_push_subs_user")
