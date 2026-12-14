"""Scope memories and chat_messages per user for multi-user isolation

Revision ID: 0004_user_scope_memory_chat
Revises: 0003_phase5_push_notifications
Create Date: 2026-12-14
"""

from __future__ import annotations

from alembic import op

revision = "0004_user_scope_memory_chat"
down_revision = "0003_phase5_push_notifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE memories ADD COLUMN user_id INTEGER REFERENCES users(id) ON DELETE CASCADE"
    )
    op.execute(
        "ALTER TABLE chat_messages ADD COLUMN user_id INTEGER REFERENCES users(id) ON DELETE CASCADE"
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_memories_user ON memories(user_id, id)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_chat_user_session ON chat_messages(user_id, session_id, id)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_chat_user_session")
    op.execute("DROP INDEX IF EXISTS idx_memories_user")
