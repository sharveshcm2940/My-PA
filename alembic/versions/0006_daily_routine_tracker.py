"""Add daily_routine_items and daily_routine_logs tables

Revision ID: 0006_daily_routine_tracker
Revises: 0005_brain_dump_and_routine
Create Date: 2026-12-19
"""

from __future__ import annotations

from alembic import op

revision = "0006_daily_routine_tracker"
down_revision = "0005_brain_dump_and_routine"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS daily_routine_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            time_slot TEXT NOT NULL DEFAULT '07:30',
            duration_minutes INTEGER NOT NULL CHECK(duration_minutes > 0 AND duration_minutes <= 600) DEFAULT 30,
            category TEXT NOT NULL DEFAULT 'study',
            is_active INTEGER NOT NULL CHECK(is_active IN (0, 1)) DEFAULT 1,
            sort_order INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_routine_items_user ON daily_routine_items(user_id, is_active, sort_order)"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS daily_routine_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            routine_item_id INTEGER NOT NULL REFERENCES daily_routine_items(id) ON DELETE CASCADE,
            log_date TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('pending', 'followed', 'skipped')) DEFAULT 'pending',
            reason TEXT NOT NULL DEFAULT '',
            checked_at TEXT,
            UNIQUE(routine_item_id, log_date)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_routine_logs_user_date ON daily_routine_logs(user_id, log_date)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS daily_routine_logs")
    op.execute("DROP TABLE IF EXISTS daily_routine_items")
