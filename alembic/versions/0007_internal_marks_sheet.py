"""Add internal_marks_entries table and earned_credits / cumulative_cgpa columns on semester_records

Revision ID: 0007_internal_marks_sheet
Revises: 0006_daily_routine_tracker
Create Date: 2026-12-19
"""

from __future__ import annotations

from alembic import op

revision = "0007_internal_marks_sheet"
down_revision = "0006_daily_routine_tracker"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE semester_records ADD COLUMN earned_credits REAL")
    op.execute("ALTER TABLE semester_records ADD COLUMN cumulative_cgpa REAL")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS internal_marks_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_label TEXT NOT NULL DEFAULT 'DEC-26',
            semester INTEGER NOT NULL CHECK(semester >= 1 AND semester <= 16),
            course_code TEXT NOT NULL,
            course_name TEXT NOT NULL,
            cat1 REAL CHECK(cat1 IS NULL OR (cat1 >= 0.0 AND cat1 <= 100.0)),
            assign1 REAL CHECK(assign1 IS NULL OR (assign1 >= 0.0 AND assign1 <= 100.0)),
            cat2 REAL CHECK(cat2 IS NULL OR (cat2 >= 0.0 AND cat2 <= 100.0)),
            assign2 REAL CHECK(assign2 IS NULL OR (assign2 >= 0.0 AND assign2 <= 100.0)),
            cat3 REAL CHECK(cat3 IS NULL OR (cat3 >= 0.0 AND cat3 <= 100.0)),
            assign3 REAL CHECK(assign3 IS NULL OR (assign3 >= 0.0 AND assign3 <= 100.0)),
            model_exam REAL CHECK(model_exam IS NULL OR (model_exam >= 0.0 AND model_exam <= 100.0)),
            subid INTEGER NOT NULL DEFAULT 1,
            courseno TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(semester, course_code)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_internal_marks_sem ON internal_marks_entries(semester, id)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS internal_marks_entries")
