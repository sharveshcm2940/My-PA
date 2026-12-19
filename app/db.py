"""SQLite connection management and schema initialization."""

from __future__ import annotations

import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from fastapi import Depends

from app.config import Settings, get_settings

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    course_category TEXT NOT NULL DEFAULT 'general',
    due_date TEXT,
    priority TEXT NOT NULL CHECK(priority IN ('low', 'medium', 'high', 'urgent')) DEFAULT 'medium',
    estimated_minutes INTEGER NOT NULL CHECK(estimated_minutes > 0),
    marks_weightage REAL CHECK(marks_weightage IS NULL OR (marks_weightage >= 0.0 AND marks_weightage <= 100.0)),
    status TEXT NOT NULL CHECK(status IN ('pending', 'in_progress', 'completed', 'missed', 'cancelled')) DEFAULT 'pending',
    recurrence TEXT NOT NULL CHECK(recurrence IN ('none', 'daily', 'weekly', 'monthly')) DEFAULT 'none',
    notes TEXT NOT NULL DEFAULT '',
    slip_count INTEGER NOT NULL DEFAULT 0,
    last_slipped_at TEXT,
    carried_over INTEGER NOT NULL CHECK(carried_over IN (0, 1)) DEFAULT 0,
    carried_over_from TEXT,
    checkin_reason TEXT NOT NULL DEFAULT '',
    completed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_status_due ON tasks(status, due_date);

CREATE TABLE IF NOT EXISTS semester_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    semester INTEGER NOT NULL UNIQUE CHECK(semester >= 1 AND semester <= 16),
    total_credits REAL NOT NULL CHECK(total_credits > 0),
    earned_credits REAL CHECK(earned_credits IS NULL OR earned_credits >= 0.0),
    sgpa REAL NOT NULL CHECK(sgpa >= 0.0 AND sgpa <= 10.0),
    cumulative_cgpa REAL CHECK(cumulative_cgpa IS NULL OR (cumulative_cgpa >= 0.0 AND cumulative_cgpa <= 10.0)),
    status TEXT NOT NULL CHECK(status IN ('completed', 'in_progress')) DEFAULT 'completed',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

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
);

CREATE INDEX IF NOT EXISTS idx_internal_marks_sem ON internal_marks_entries(semester, id);

CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    credits REAL NOT NULL CHECK(credits >= 0.0),
    semester INTEGER NOT NULL CHECK(semester >= 1 AND semester <= 16),
    grade_point REAL CHECK(grade_point IS NULL OR (grade_point >= 0.0 AND grade_point <= 10.0)),
    study_hours_estimate REAL CHECK(study_hours_estimate IS NULL OR study_hours_estimate > 0.0),
    is_retake INTEGER NOT NULL CHECK(is_retake IN (0, 1)) DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('upcoming', 'ongoing', 'completed')) DEFAULT 'ongoing',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(code, semester)
);

CREATE INDEX IF NOT EXISTS idx_courses_semester ON courses(semester);

CREATE TABLE IF NOT EXISTS grading_scale (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    min_percentage REAL NOT NULL UNIQUE CHECK(min_percentage >= 0.0 AND min_percentage <= 100.0),
    grade_point REAL NOT NULL CHECK(grade_point >= 0.0 AND grade_point <= 10.0),
    letter_grade TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS course_topics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    order_index INTEGER NOT NULL DEFAULT 0,
    estimated_minutes INTEGER NOT NULL CHECK(estimated_minutes > 0) DEFAULT 45,
    mastery_level INTEGER NOT NULL CHECK(mastery_level >= 0 AND mastery_level <= 100) DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(course_id, name)
);

CREATE TABLE IF NOT EXISTS study_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL UNIQUE REFERENCES courses(id) ON DELETE CASCADE,
    exam_date TEXT NOT NULL,
    plan_json TEXT NOT NULL,
    summary_text TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS teaching_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id INTEGER NOT NULL REFERENCES course_topics(id) ON DELETE CASCADE,
    topic_name TEXT NOT NULL,
    explanation TEXT NOT NULL,
    quiz_json TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'ollama',
    status TEXT NOT NULL CHECK(status IN ('awaiting_answers', 'completed')) DEFAULT 'awaiting_answers',
    created_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS weak_points (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id INTEGER REFERENCES course_topics(id) ON DELETE CASCADE,
    placement_category TEXT,
    source_kind TEXT NOT NULL DEFAULT 'course_topic',
    session_id INTEGER REFERENCES teaching_sessions(id) ON DELETE SET NULL,
    question TEXT NOT NULL,
    student_answer TEXT NOT NULL DEFAULT '',
    expected_answer TEXT NOT NULL,
    gap_explanation TEXT NOT NULL,
    interval_step INTEGER NOT NULL DEFAULT 0,
    interval_days INTEGER NOT NULL DEFAULT 1,
    next_review_date TEXT NOT NULL,
    review_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active', 'mastered')) DEFAULT 'active',
    last_reviewed_at TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_weak_points_due ON weak_points(status, next_review_date);

CREATE TABLE IF NOT EXISTS assessments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('exam', 'midterm', 'quiz', 'assignment', 'lab', 'project', 'other')) DEFAULT 'exam',
    exam_date TEXT,
    marks_obtained REAL CHECK(marks_obtained IS NULL OR marks_obtained >= 0.0),
    max_marks REAL NOT NULL CHECK(max_marks > 0.0),
    weightage REAL NOT NULL CHECK(weightage >= 0.0 AND weightage <= 100.0),
    status TEXT NOT NULL CHECK(status IN ('upcoming', 'completed', 'missed')) DEFAULT 'upcoming',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assessments_course_date ON assessments(course_id, exam_date);

CREATE TABLE IF NOT EXISTS placement_topics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL CHECK(category IN (
        'aptitude', 'dsa', 'core_cs', 'sql', 'hr', 'communication',
        'ai_ml', 'fullstack', 'system_design', 'other'
    )) DEFAULT 'dsa',
    proficiency INTEGER NOT NULL CHECK(proficiency >= 0 AND proficiency <= 100) DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('not_started', 'learning', 'practicing', 'confident')) DEFAULT 'not_started',
    target_date TEXT,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS practice_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id INTEGER REFERENCES placement_topics(id) ON DELETE SET NULL,
    category TEXT NOT NULL DEFAULT 'dsa',
    title TEXT NOT NULL,
    platform TEXT NOT NULL DEFAULT 'local',
    difficulty TEXT NOT NULL CHECK(difficulty IN ('easy', 'medium', 'hard')) DEFAULT 'medium',
    minutes_spent INTEGER NOT NULL CHECK(minutes_spent > 0),
    solved INTEGER NOT NULL CHECK(solved IN (0, 1)) DEFAULT 1,
    solved_without_ai INTEGER NOT NULL CHECK(solved_without_ai IN (0, 1)) DEFAULT 1,
    notes TEXT NOT NULL DEFAULT '',
    logged_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mock_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    company_or_type TEXT NOT NULL DEFAULT 'general',
    mock_date TEXT NOT NULL,
    score REAL NOT NULL CHECK(score >= 0.0),
    max_score REAL NOT NULL CHECK(max_score > 0.0),
    weak_areas TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS company_tracker (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_name TEXT NOT NULL,
    role TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('target', 'applied', 'oa', 'interview', 'offer', 'rejected')) DEFAULT 'target',
    min_cgpa REAL CHECK(min_cgpa IS NULL OR (min_cgpa >= 0.0 AND min_cgpa <= 10.0)),
    deadline_date TEXT,
    rounds_json TEXT NOT NULL DEFAULT '[]',
    ctc_lpa REAL CHECK(ctc_lpa IS NULL OR ctc_lpa >= 0.0),
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS placement_diagnostics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    questions_json TEXT NOT NULL,
    answers_json TEXT,
    topic_scores_json TEXT,
    overall_percentage REAL,
    status TEXT NOT NULL CHECK(status IN ('pending', 'completed')) DEFAULT 'pending',
    created_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS placement_roadmaps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    diagnostic_id INTEGER REFERENCES placement_diagnostics(id) ON DELETE SET NULL,
    weeks_json TEXT NOT NULL,
    completed_weeks_json TEXT NOT NULL DEFAULT '[]',
    summary_text TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS daily_practice_sets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    practice_date TEXT NOT NULL UNIQUE,
    items_json TEXT NOT NULL,
    results_json TEXT,
    status TEXT NOT NULL CHECK(status IN ('pending', 'completed')) DEFAULT 'pending',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS placement_mentor_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    problem_title TEXT NOT NULL,
    problem_statement TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'python',
    student_attempt TEXT NOT NULL DEFAULT '',
    stage_unlocked INTEGER NOT NULL DEFAULT 0,
    stages_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mock_interview_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    interview_type TEXT NOT NULL,
    target_role TEXT NOT NULL DEFAULT 'Software Engineer',
    company_name TEXT NOT NULL DEFAULT '',
    turns_json TEXT NOT NULL,
    max_questions INTEGER NOT NULL DEFAULT 3,
    current_question TEXT NOT NULL,
    feedback_json TEXT,
    status TEXT NOT NULL CHECK(status IN ('in_progress', 'completed')) DEFAULT 'in_progress',
    created_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS resume_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_role TEXT NOT NULL,
    resume_text TEXT NOT NULL,
    fixes_json TEXT NOT NULL,
    summary TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'local',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK(kind IN ('note', 'conversation_summary')),
    title TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL,
    tags TEXT NOT NULL DEFAULT '',
    embedding_json TEXT NOT NULL,
    embedding_source TEXT NOT NULL,
    embedding_dim INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_memories_user ON memories(user_id, id);

CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_chat_session_created ON chat_messages(session_id, id);
CREATE INDEX IF NOT EXISTS idx_chat_user_session ON chat_messages(user_id, session_id, id);

CREATE TABLE IF NOT EXISTS chat_session_summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_key TEXT NOT NULL,
    session_id TEXT NOT NULL,
    summary_text TEXT NOT NULL DEFAULT '',
    summarized_up_to_id INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    UNIQUE(user_key, session_id)
);

CREATE TABLE IF NOT EXISTS daily_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_date TEXT NOT NULL UNIQUE,
    plan_json TEXT NOT NULL,
    summary_text TEXT NOT NULL,
    total_estimated_minutes INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS daily_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    review_date TEXT NOT NULL UNIQUE,
    completed_count INTEGER NOT NULL,
    incomplete_count INTEGER NOT NULL,
    prompt_text TEXT NOT NULL,
    incomplete_tasks_json TEXT NOT NULL,
    user_reflection TEXT,
    status TEXT NOT NULL CHECK(status IN ('pending_review', 'reviewed')) DEFAULT 'pending_review',
    created_at TEXT NOT NULL,
    reviewed_at TEXT
);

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

CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user ON refresh_tokens(user_id, family_id);

CREATE TABLE IF NOT EXISTS auth_tokens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    purpose TEXT NOT NULL CHECK(purpose IN ('verify_email', 'reset_password')),
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    used_at TEXT,
    created_at TEXT NOT NULL
);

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

CREATE TABLE IF NOT EXISTS study_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    topic_id INTEGER REFERENCES course_topics(id) ON DELETE SET NULL,
    duration_minutes INTEGER NOT NULL CHECK(duration_minutes > 0 AND duration_minutes <= 600),
    mode TEXT NOT NULL CHECK(mode IN ('pomodoro', 'revision', 'deep_work')) DEFAULT 'pomodoro',
    notes TEXT NOT NULL DEFAULT '',
    logged_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_study_sessions_course ON study_sessions(course_id, logged_at);

CREATE TABLE IF NOT EXISTS user_settings (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    theme TEXT NOT NULL CHECK(theme IN ('light', 'dark', 'system')) DEFAULT 'system',
    notifications_enabled INTEGER NOT NULL CHECK(notifications_enabled IN (0, 1)) DEFAULT 1,
    morning_plan_notify INTEGER NOT NULL CHECK(morning_plan_notify IN (0, 1)) DEFAULT 1,
    evening_checkin_notify INTEGER NOT NULL CHECK(evening_checkin_notify IN (0, 1)) DEFAULT 1,
    exam_reminder_notify INTEGER NOT NULL CHECK(exam_reminder_notify IN (0, 1)) DEFAULT 1,
    quiet_hours_start TEXT NOT NULL DEFAULT '22:30',
    quiet_hours_end TEXT NOT NULL DEFAULT '07:00',
    routine_timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
    morning_plan_time TEXT NOT NULL DEFAULT '07:00',
    evening_checkin_time TEXT NOT NULL DEFAULT '22:00',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS push_subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    endpoint TEXT NOT NULL UNIQUE,
    p256dh TEXT NOT NULL,
    auth TEXT NOT NULL,
    user_agent TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_push_subs_user ON push_subscriptions(user_id);

CREATE TABLE IF NOT EXISTS notification_deliveries (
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
);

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
);

CREATE INDEX IF NOT EXISTS idx_routine_items_user ON daily_routine_items(user_id, is_active, sort_order);

CREATE TABLE IF NOT EXISTS daily_routine_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    routine_item_id INTEGER NOT NULL REFERENCES daily_routine_items(id) ON DELETE CASCADE,
    log_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending', 'followed', 'skipped')) DEFAULT 'pending',
    reason TEXT NOT NULL DEFAULT '',
    checked_at TEXT,
    UNIQUE(routine_item_id, log_date)
);

CREATE INDEX IF NOT EXISTS idx_routine_logs_user_date ON daily_routine_logs(user_id, log_date);
"""


def create_connection(db_path: str) -> sqlite3.Connection:
    """Open a SQLite connection configured with Row factory and foreign keys."""
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    if db_path != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def _migrate_tables(conn: sqlite3.Connection) -> None:
    """Ensure newer columns exist on pre-existing SQLite databases and seed default grading scale."""
    task_cols = {row["name"] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()}
    if "marks_weightage" not in task_cols:
        conn.execute(
            "ALTER TABLE tasks ADD COLUMN marks_weightage REAL "
            "CHECK(marks_weightage IS NULL OR (marks_weightage >= 0.0 AND marks_weightage <= 100.0))"
        )
    if "slip_count" not in task_cols:
        conn.execute("ALTER TABLE tasks ADD COLUMN slip_count INTEGER NOT NULL DEFAULT 0")
    if "last_slipped_at" not in task_cols:
        conn.execute("ALTER TABLE tasks ADD COLUMN last_slipped_at TEXT")
    if "carried_over" not in task_cols:
        conn.execute("ALTER TABLE tasks ADD COLUMN carried_over INTEGER NOT NULL DEFAULT 0")
    if "carried_over_from" not in task_cols:
        conn.execute("ALTER TABLE tasks ADD COLUMN carried_over_from TEXT")
    if "checkin_reason" not in task_cols:
        conn.execute("ALTER TABLE tasks ADD COLUMN checkin_reason TEXT NOT NULL DEFAULT ''")

    settings_cols = {row["name"] for row in conn.execute("PRAGMA table_info(user_settings)").fetchall()}
    if settings_cols:
        if "routine_timezone" not in settings_cols:
            conn.execute("ALTER TABLE user_settings ADD COLUMN routine_timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata'")
        if "morning_plan_time" not in settings_cols:
            conn.execute("ALTER TABLE user_settings ADD COLUMN morning_plan_time TEXT NOT NULL DEFAULT '07:00'")
        if "evening_checkin_time" not in settings_cols:
            conn.execute("ALTER TABLE user_settings ADD COLUMN evening_checkin_time TEXT NOT NULL DEFAULT '22:00'")

    nd_row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'notification_deliveries'"
    ).fetchone()
    if nd_row is not None and "'in_app_only'" not in str(nd_row["sql"]):
        conn.execute("PRAGMA foreign_keys = OFF;")
        conn.executescript(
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
            );
            INSERT INTO notification_deliveries_new (id, user_id, notification_type, dedupe_key, title, body, status, created_at)
            SELECT id, user_id, notification_type, dedupe_key, title, body, status, created_at FROM notification_deliveries;
            DROP TABLE notification_deliveries;
            ALTER TABLE notification_deliveries_new RENAME TO notification_deliveries;
            """
        )
        conn.execute("PRAGMA foreign_keys = ON;")

    sem_cols = {row["name"] for row in conn.execute("PRAGMA table_info(semester_records)").fetchall()}
    if sem_cols:
        if "earned_credits" not in sem_cols:
            conn.execute("ALTER TABLE semester_records ADD COLUMN earned_credits REAL")
        if "cumulative_cgpa" not in sem_cols:
            conn.execute("ALTER TABLE semester_records ADD COLUMN cumulative_cgpa REAL")

    course_cols = {row["name"] for row in conn.execute("PRAGMA table_info(courses)").fetchall()}
    if "study_hours_estimate" not in course_cols:
        conn.execute(
            "ALTER TABLE courses ADD COLUMN study_hours_estimate REAL "
            "CHECK(study_hours_estimate IS NULL OR study_hours_estimate > 0.0)"
        )
    if "is_retake" not in course_cols:
        conn.execute("ALTER TABLE courses ADD COLUMN is_retake INTEGER NOT NULL DEFAULT 0")

    c_sql_row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'courses'"
    ).fetchone()
    if c_sql_row is not None and "UNIQUE(code, semester)" not in str(c_sql_row["sql"]):
        conn.execute("PRAGMA foreign_keys = OFF;")
        conn.executescript(
            """
            CREATE TABLE courses_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL,
                name TEXT NOT NULL,
                credits REAL NOT NULL CHECK(credits >= 0.0),
                semester INTEGER NOT NULL CHECK(semester >= 1 AND semester <= 16),
                grade_point REAL CHECK(grade_point IS NULL OR (grade_point >= 0.0 AND grade_point <= 10.0)),
                study_hours_estimate REAL CHECK(study_hours_estimate IS NULL OR study_hours_estimate > 0.0),
                is_retake INTEGER NOT NULL CHECK(is_retake IN (0, 1)) DEFAULT 0,
                status TEXT NOT NULL CHECK(status IN ('upcoming', 'ongoing', 'completed')) DEFAULT 'ongoing',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(code, semester)
            );
            INSERT INTO courses_new (id, code, name, credits, semester, grade_point, study_hours_estimate, is_retake, status, created_at, updated_at)
            SELECT id, code, name, credits, semester, grade_point, study_hours_estimate, is_retake, status, created_at, updated_at FROM courses;
            DROP TABLE courses;
            ALTER TABLE courses_new RENAME TO courses;
            CREATE INDEX IF NOT EXISTS idx_courses_semester ON courses(semester);
            """
        )
        conn.execute("PRAGMA foreign_keys = ON;")

    wp_cols = {row["name"] for row in conn.execute("PRAGMA table_info(weak_points)").fetchall()}
    if "placement_category" not in wp_cols:
        conn.execute("PRAGMA foreign_keys = OFF;")
        conn.executescript(
            """
            CREATE TABLE weak_points_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic_id INTEGER REFERENCES course_topics(id) ON DELETE CASCADE,
                placement_category TEXT,
                source_kind TEXT NOT NULL DEFAULT 'course_topic',
                session_id INTEGER REFERENCES teaching_sessions(id) ON DELETE SET NULL,
                question TEXT NOT NULL,
                student_answer TEXT NOT NULL DEFAULT '',
                expected_answer TEXT NOT NULL,
                gap_explanation TEXT NOT NULL,
                interval_step INTEGER NOT NULL DEFAULT 0,
                interval_days INTEGER NOT NULL DEFAULT 1,
                next_review_date TEXT NOT NULL,
                review_count INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL CHECK(status IN ('active', 'mastered')) DEFAULT 'active',
                last_reviewed_at TEXT,
                created_at TEXT NOT NULL
            );
            INSERT INTO weak_points_new (
                id, topic_id, session_id, question, student_answer, expected_answer,
                gap_explanation, interval_step, interval_days, next_review_date,
                review_count, status, last_reviewed_at, created_at
            )
            SELECT
                id, topic_id, session_id, question, student_answer, expected_answer,
                gap_explanation, interval_step, interval_days, next_review_date,
                review_count, status, last_reviewed_at, created_at
            FROM weak_points;
            DROP TABLE weak_points;
            ALTER TABLE weak_points_new RENAME TO weak_points;
            CREATE INDEX IF NOT EXISTS idx_weak_points_due ON weak_points(status, next_review_date);
            """
        )
        conn.execute("PRAGMA foreign_keys = ON;")

    practice_cols = {row["name"] for row in conn.execute("PRAGMA table_info(practice_logs)").fetchall()}
    if "category" not in practice_cols:
        conn.execute("ALTER TABLE practice_logs ADD COLUMN category TEXT NOT NULL DEFAULT 'dsa'")

    company_cols = {row["name"] for row in conn.execute("PRAGMA table_info(company_tracker)").fetchall()}
    if "rounds_json" not in company_cols:
        conn.execute("ALTER TABLE company_tracker ADD COLUMN rounds_json TEXT NOT NULL DEFAULT '[]'")

    pt_row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'placement_topics'"
    ).fetchone()
    if pt_row is not None and "'sql'" not in str(pt_row["sql"]):
        conn.execute("PRAGMA foreign_keys = OFF;")
        conn.executescript(
            """
            CREATE TABLE placement_topics_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                category TEXT NOT NULL CHECK(category IN (
                    'aptitude', 'dsa', 'core_cs', 'sql', 'hr', 'communication',
                    'ai_ml', 'fullstack', 'system_design', 'other'
                )) DEFAULT 'dsa',
                proficiency INTEGER NOT NULL CHECK(proficiency >= 0 AND proficiency <= 100) DEFAULT 0,
                status TEXT NOT NULL CHECK(status IN ('not_started', 'learning', 'practicing', 'confident')) DEFAULT 'not_started',
                target_date TEXT,
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            INSERT INTO placement_topics_new SELECT * FROM placement_topics;
            DROP TABLE placement_topics;
            ALTER TABLE placement_topics_new RENAME TO placement_topics;
            """
        )
        conn.execute("PRAGMA foreign_keys = ON;")

    roadmap_cols = {row["name"] for row in conn.execute("PRAGMA table_info(placement_roadmaps)").fetchall()}
    if roadmap_cols and "completed_weeks_json" not in roadmap_cols:
        conn.execute(
            "ALTER TABLE placement_roadmaps ADD COLUMN completed_weeks_json TEXT NOT NULL DEFAULT '[]'"
        )

    mem_cols = {row["name"] for row in conn.execute("PRAGMA table_info(memories)").fetchall()}
    if mem_cols and "user_id" not in mem_cols:
        conn.execute("ALTER TABLE memories ADD COLUMN user_id INTEGER REFERENCES users(id) ON DELETE CASCADE")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_memories_user ON memories(user_id, id)")

    chat_cols = {row["name"] for row in conn.execute("PRAGMA table_info(chat_messages)").fetchall()}
    if chat_cols and "user_id" not in chat_cols:
        conn.execute("ALTER TABLE chat_messages ADD COLUMN user_id INTEGER REFERENCES users(id) ON DELETE CASCADE")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_chat_user_session ON chat_messages(user_id, session_id, id)")

    existing_scale = conn.execute("SELECT COUNT(*) FROM grading_scale").fetchone()[0]
    if existing_scale == 0:
        conn.executemany(
            "INSERT INTO grading_scale (min_percentage, grade_point, letter_grade) VALUES (?, ?, ?)",
            [
                (90.0, 10.0, "O"),
                (80.0, 9.0, "A+"),
                (70.0, 8.0, "A"),
                (60.0, 7.0, "B+"),
                (50.0, 6.0, "B"),
                (40.0, 5.0, "C"),
                (0.0, 0.0, "F"),
            ],
        )


def init_db(db_path: str) -> None:
    """Initialize all SQLite tables and indexes."""
    conn = create_connection(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        _migrate_tables(conn)
        conn.commit()
    finally:
        conn.close()


@contextmanager
def db_session(db_path: str) -> Generator[sqlite3.Connection, None, None]:
    """Context manager yielding a SQLite connection that closes cleanly."""
    conn = create_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_db(settings: Settings = Depends(get_settings)) -> Generator[sqlite3.Connection, None, None]:
    """FastAPI dependency providing a per-request SQLite connection."""
    conn = create_connection(settings.db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
