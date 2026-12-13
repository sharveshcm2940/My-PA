"""Chat context assembly and streaming response orchestration."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime
from pathlib import Path

import httpx

from app.config import Settings
from app.exceptions import SenseiError
from app.schemas.chat import ChatMessageRead, ChatRequest, ChatSessionRead
from app.services import academics_service, memory_service, placement_service, scheduler_service
from app.services.ollama_client import OllamaClient


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def load_system_prompt(path: Path) -> str:
    """Load the system prompt from prompts/system.txt."""
    if path.exists():
        text = path.read_text(encoding="utf-8").strip()
        if text:
            return text
    return (
        'You are "Sensei", a personal mentor, teacher, and commander for a college student. '
        "Use only verified student records; never guess marks or dates."
    )


def build_student_context(
    conn: sqlite3.Connection,
    *,
    retrieved_memories: list[dict[str, object]],
    today: date | None = None,
    user_id: int | None = None,
    timezone_name: str = "Asia/Kolkata",
) -> str:
    """Assemble live student profile, academic, task, placement, and memory context for the LLM."""
    ref_date = today or datetime.now(scheduler_service.get_tz(timezone_name)).date()
    sections: list[str] = [f"Current Date: {ref_date.isoformat()}"]

    # 0. Student profile (when available)
    profile_row = None
    if user_id is not None:
        profile_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if profile_row is None:
        profile_row = conn.execute(
            "SELECT * FROM users ORDER BY onboarding_completed DESC, id DESC LIMIT 1"
        ).fetchone()
    if profile_row is not None:
        profile_bits = [f"Name: {profile_row['name']}"]
        if profile_row["college"]:
            profile_bits.append(f"College: {profile_row['college']}")
        if profile_row["year_of_study"]:
            profile_bits.append(f"Year/Branch: {profile_row['year_of_study']}")
        if profile_row["target_cgpa"] is not None:
            profile_bits.append(f"Target CGPA: {profile_row['target_cgpa']}")
        if profile_row["weekly_free_hours"] is not None:
            profile_bits.append(f"Weekly Free Hours: {profile_row['weekly_free_hours']}")
        if profile_row["best_study_time"]:
            profile_bits.append(f"Best Study Time: {profile_row['best_study_time']}")
        sections.append("[STUDENT PROFILE]\n" + "\n".join(profile_bits))

    # 1. Academics: CGPA, semester SGPAs, courses, upcoming exams, recent marks
    cgpa_summary = academics_service.get_cgpa_summary_from_db(conn)
    sem_records = academics_service.list_semester_records(conn)
    courses = academics_service.list_courses(conn)
    upcoming_assessments = conn.execute(
        """
        SELECT a.title, a.kind, a.exam_date, a.weightage, c.code, c.name
        FROM assessments a
        JOIN courses c ON c.id = a.course_id
        WHERE a.status = 'upcoming'
        ORDER BY CASE WHEN a.exam_date IS NULL THEN 1 ELSE 0 END, a.exam_date ASC
        LIMIT 20
        """
    ).fetchall()
    recent_marks = conn.execute(
        """
        SELECT a.title, a.kind, a.marks_obtained, a.max_marks, a.weightage, c.code
        FROM assessments a
        JOIN courses c ON c.id = a.course_id
        WHERE a.marks_obtained IS NOT NULL
        ORDER BY a.updated_at DESC
        LIMIT 20
        """
    ).fetchall()

    acad_lines = [
        (
            f"Recorded CGPA: {cgpa_summary.recorded_cgpa if cgpa_summary.recorded_cgpa is not None else 'Unknown'} "
            f"(Completed credits: {cgpa_summary.completed_credits})"
        ),
        f"Projected CGPA: {cgpa_summary.projected_cgpa if cgpa_summary.projected_cgpa is not None else 'Unknown'}",
    ]
    if sem_records:
        acad_lines.append(
            "Semester Records: "
            + "; ".join(f"Sem {s.semester}: SGPA {s.sgpa} ({s.total_credits} cr)" for s in sem_records)
        )
    else:
        acad_lines.append("Semester Records: None recorded")
    if courses:
        course_strs = [
            f"{c.code} {c.name} ({c.credits} cr, sem {c.semester}, est={c.estimated_percentage}%)"
            if c.estimated_percentage is not None
            else f"{c.code} {c.name} ({c.credits} cr, sem {c.semester})"
            for c in courses
        ]
        acad_lines.append("Courses: " + "; ".join(course_strs))
    else:
        acad_lines.append("Courses: None recorded")
    if upcoming_assessments:
        exam_strs = [
            f"{e['code']} {e['title']} ({e['kind']}, date={e['exam_date'] or 'TBD'}, weight={e['weightage']}%)"
            for e in upcoming_assessments
        ]
        acad_lines.append("Upcoming Exams/Assessments: " + "; ".join(exam_strs))
    else:
        acad_lines.append("Upcoming Exams/Assessments: None recorded")
    if recent_marks:
        mark_strs = [
            f"{m['code']} {m['title']}: {m['marks_obtained']}/{m['max_marks']} (wt {m['weightage']}%)"
            for m in recent_marks
        ]
        acad_lines.append("Recent Marks: " + "; ".join(mark_strs))
    else:
        acad_lines.append("Recent Marks: None recorded")

    due_weak_points = conn.execute(
        """
        SELECT w.id, w.question, w.interval_days, w.next_review_date,
               COALESCE(t.name, w.placement_category, 'general') AS topic_name
        FROM weak_points w
        LEFT JOIN course_topics t ON t.id = w.topic_id
        WHERE w.status = 'active' AND w.next_review_date <= ?
        ORDER BY w.next_review_date ASC
        LIMIT 8
        """,
        (ref_date.isoformat(),),
    ).fetchall()
    if due_weak_points:
        wp_strs = [
            f"#{w['id']} [{w['topic_name']}, {w['interval_days']}d interval] {w['question']}"
            for w in due_weak_points
        ]
        acad_lines.append("Due Spaced-Repetition Weak Points: " + "; ".join(wp_strs))
    sections.append("[ACADEMICS]\n" + "\n".join(acad_lines))

    # 2. Tasks (active + recently completed)
    active_tasks = conn.execute(
        """
        SELECT id, title, course_category, due_date, priority, estimated_minutes, marks_weightage, slip_count, status
        FROM tasks
        WHERE status IN ('in_progress', 'pending', 'missed')
        ORDER BY
            CASE status WHEN 'missed' THEN 0 WHEN 'in_progress' THEN 1 ELSE 2 END,
            CASE WHEN due_date IS NULL THEN 1 ELSE 0 END,
            due_date ASC,
            CASE priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END
        LIMIT 20
        """
    ).fetchall()
    completed_tasks = conn.execute(
        """
        SELECT id, title, course_category, due_date, estimated_minutes
        FROM tasks
        WHERE status = 'completed'
        ORDER BY updated_at DESC
        LIMIT 10
        """
    ).fetchall()
    if active_tasks:
        task_lines = [
            f"#{t['id']} [{t['status']}|{t['priority']}] {t['title']} "
            f"({t['course_category']}, due={t['due_date'] or 'none'}, ~{t['estimated_minutes']}m"
            + (f", wt={t['marks_weightage']}%" if t["marks_weightage"] is not None else "")
            + (f", slipped={t['slip_count']}x" if t["slip_count"] else "")
            + ")"
            for t in active_tasks
        ]
        sections.append("[ACTIVE TASKS]\n" + "\n".join(task_lines))
    else:
        sections.append("[ACTIVE TASKS]\nNo active tasks recorded.")

    if completed_tasks:
        done_lines = [
            f"#{t['id']} [completed] {t['title']} ({t['course_category']}, due={t['due_date'] or 'none'}, {t['estimated_minutes']}m)"
            for t in completed_tasks
        ]
        sections.append("[COMPLETED TASKS]\n" + "\n".join(done_lines))

    # 3. Placement summary
    placement = placement_service.get_placement_summary(conn)
    stats = placement.get("practice_stats", {})
    place_lines = [
        (
            f"Practice sessions: {stats.get('total_sessions', 0)}, "
            f"Minutes: {stats.get('total_minutes', 0)}, "
            f"Solved without AI: {stats.get('independent_count', 0)}"
        )
    ]
    weak_topics = placement.get("weakest_topics", [])
    if weak_topics:
        place_lines.append(
            "Weakest topics: " + ", ".join(f"{t['name']} ({t['proficiency']}%)" for t in weak_topics)
        )
    recent_mocks = placement.get("recent_mocks", [])
    if recent_mocks:
        place_lines.append(
            "Recent mocks: "
            + "; ".join(f"{m['title']} ({m['score']}/{m['max_score']})" for m in recent_mocks[:3])
        )
    companies = placement.get("companies", [])
    if companies:
        place_lines.append(
            "Target companies: "
            + "; ".join(
                f"{c['company_name']} - {c['role']} [status={c['status']}, min_cgpa={c['min_cgpa']}, "
                f"deadline={c['deadline_date'] or 'TBD'}, rounds={','.join(c['rounds']) or 'TBD'}]"
                for c in companies
            )
        )
    cutoff_warnings = placement.get("cutoff_warnings", [])
    if cutoff_warnings:
        place_lines.append("Cutoff Warnings: " + " | ".join(str(w) for w in cutoff_warnings[:5]))
    deadline_reminders = placement.get("deadline_reminders", [])
    if deadline_reminders:
        place_lines.append("Company Deadline Reminders: " + " | ".join(str(d) for d in deadline_reminders[:5]))
    mentor_sessions = conn.execute(
        "SELECT id, problem_title, stage_unlocked FROM placement_mentor_sessions WHERE stage_unlocked < 4 ORDER BY id DESC LIMIT 3"
    ).fetchall()
    if mentor_sessions:
        place_lines.append(
            "Active Coding Hint Sessions (NEVER give full code before hints): "
            + "; ".join(f"#{m['id']} {m['problem_title']} (stage {m['stage_unlocked']}/4)" for m in mentor_sessions)
        )
    sections.append("[PLACEMENT]\n" + "\n".join(place_lines))

    # 4. Today's plan & pending evening check-in (if present)
    plan_row = conn.execute(
        "SELECT summary_text FROM daily_plans WHERE plan_date = ?", (ref_date.isoformat(),)
    ).fetchone()
    if plan_row is not None:
        sections.append("[TODAY'S PLAN]\n" + plan_row["summary_text"])

    pending_review = conn.execute(
        "SELECT prompt_text FROM daily_reviews WHERE status = 'pending_review' ORDER BY review_date DESC LIMIT 1"
    ).fetchone()
    if pending_review is not None:
        sections.append("[PENDING EVENING CHECK-IN]\n" + pending_review["prompt_text"])

    # 5. Relevant memories
    if retrieved_memories:
        mem_lines = [
            f"- ({m['kind']}, score={m['score']}) {m['title']}: {m['content']}"
            if m.get("title")
            else f"- ({m['kind']}, score={m['score']}) {m['content']}"
            for m in retrieved_memories
        ]
        sections.append("[RELEVANT MEMORIES]\n" + "\n".join(mem_lines))

    return "\n\n".join(sections)


def get_chat_history(conn: sqlite3.Connection, session_id: str, *, limit: int = 20) -> list[ChatMessageRead]:
    rows = conn.execute(
        """
        SELECT id, session_id, role, content, created_at
        FROM chat_messages
        WHERE session_id = ?
        ORDER BY id DESC
        LIMIT ?
        """,
        (session_id, limit),
    ).fetchall()
    return [ChatMessageRead(**dict(r)) for r in reversed(rows)]


def list_chat_sessions(conn: sqlite3.Connection, *, limit: int = 12) -> list[ChatSessionRead]:
    rows = conn.execute(
        """
        SELECT cm.session_id,
               COUNT(*) AS message_count,
               MAX(cm.created_at) AS updated_at,
               (
                   SELECT content FROM chat_messages c2
                   WHERE c2.session_id = cm.session_id
                   ORDER BY c2.id DESC LIMIT 1
               ) AS last_message
        FROM chat_messages cm
        GROUP BY cm.session_id
        ORDER BY updated_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [
        ChatSessionRead(
            session_id=str(r["session_id"]),
            message_count=int(r["message_count"]),
            last_message=str(r["last_message"] or "")[:120],
            updated_at=str(r["updated_at"]),
        )
        for r in rows
    ]


async def prepare_and_stream_chat(
    conn: sqlite3.Connection,
    payload: ChatRequest,
    settings: Settings,
    ollama_client: OllamaClient,
    *,
    user_id: int | None = None,
) -> AsyncIterator[str]:
    """Retrieve context + memories, stream Ollama tokens as SSE, and persist chat history."""
    top_k = payload.memory_top_k or settings.memory_top_k
    retrieved = (
        await memory_service.search_memories(conn, payload.message, ollama_client, top_k=top_k)
        if payload.include_memory
        else []
    )
    retrieved_dicts = [m.model_dump() for m in retrieved]

    system_prompt = load_system_prompt(settings.system_prompt_path)
    context_block = build_student_context(
        conn,
        retrieved_memories=retrieved_dicts,
        user_id=user_id,
        timezone_name=settings.timezone,
    )

    history_rows = conn.execute(
        """
        SELECT role, content
        FROM chat_messages
        WHERE session_id = ?
        ORDER BY id DESC
        LIMIT 10
        """,
        (payload.session_id,),
    ).fetchall()
    history_messages = [{"role": r["role"], "content": r["content"]} for r in reversed(history_rows)]

    messages: list[dict[str, str]] = [
        {"role": "system", "content": f"{system_prompt}\n\n--- STUDENT CONTEXT ---\n{context_block}"},
        *history_messages,
        {"role": "user", "content": payload.message.strip()},
    ]

    # Connect to Ollama before returning the StreamingResponse so connection errors return HTTP 503 JSON.
    token_stream = await ollama_client.stream_chat(messages)

    conn.execute(
        "INSERT INTO chat_messages (session_id, role, content, created_at) VALUES (?, 'user', ?, ?)",
        (payload.session_id, payload.message.strip(), _utc_now_iso()),
    )
    conn.commit()

    async def _sse_stream() -> AsyncIterator[str]:
        chunks: list[str] = []
        try:
            async for token in token_stream:
                chunks.append(token)
                yield f"data: {json.dumps({'type': 'token', 'content': token})}\n\n"
        except (SenseiError, httpx.HTTPError, OSError, ValueError, RuntimeError) as exc:
            yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"
            return

        full_reply = "".join(chunks)
        conn.execute(
            "INSERT INTO chat_messages (session_id, role, content, created_at) VALUES (?, 'assistant', ?, ?)",
            (payload.session_id, full_reply, _utc_now_iso()),
        )
        conn.commit()

        done_payload = {
            "type": "done",
            "session_id": payload.session_id,
            "retrieved_memories": [
                {"id": m.id, "kind": m.kind, "title": m.title, "score": m.score} for m in retrieved
            ],
        }
        yield f"data: {json.dumps(done_payload)}\n\n"

    return _sse_stream()
