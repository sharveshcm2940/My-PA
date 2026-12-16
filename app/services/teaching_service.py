"""Teaching mode (first-principles explanation + quiz) and spaced repetition (1, 3, 7, 21 days)."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import UTC, date, datetime, timedelta

from app.exceptions import NotFoundError, OllamaUnavailableError, ValidationDomainError
from app.schemas.academics import (
    QuizEvaluationItem,
    QuizQuestion,
    TeachingSessionRead,
    TeachStartRequest,
    TeachSubmitRequest,
    TeachSubmitResponse,
    WeakPointRead,
    WeakPointReviewRequest,
)
from app.services.ollama_client import OllamaClient, call_json_with_repair, client_for_feature

SPACED_INTERVALS_DAYS: tuple[int, ...] = (1, 3, 7, 21)
_WORD_RE = re.compile(r"[a-z0-9]+")


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def next_spaced_interval(current_step: int, recalled_correctly: bool) -> tuple[int, int, str]:
    """
    Compute (next_step, interval_days, status) along the 1, 3, 7, 21-day spaced schedule.

    Forgetting resets back to step 0 (1 day). Recalling past the 21-day step marks the item mastered.
    """
    if not recalled_correctly:
        return 0, SPACED_INTERVALS_DAYS[0], "active"

    next_step = current_step + 1
    if next_step >= len(SPACED_INTERVALS_DAYS):
        return len(SPACED_INTERVALS_DAYS) - 1, SPACED_INTERVALS_DAYS[-1], "mastered"
    return next_step, SPACED_INTERVALS_DAYS[next_step], "active"


def _row_to_weak_point(row: sqlite3.Row) -> WeakPointRead:
    keys = row.keys()
    placement_cat = row["placement_category"] if "placement_category" in keys else None
    topic_name = row["topic_name"] if "topic_name" in keys and row["topic_name"] else (
        f"Placement: {placement_cat}" if placement_cat else None
    )
    return WeakPointRead(
        id=row["id"],
        topic_id=row["topic_id"],
        placement_category=placement_cat,
        source_kind=row["source_kind"] if "source_kind" in keys else "course_topic",
        topic_name=topic_name,
        session_id=row["session_id"],
        question=row["question"],
        student_answer=row["student_answer"],
        expected_answer=row["expected_answer"],
        gap_explanation=row["gap_explanation"],
        interval_step=int(row["interval_step"]),
        interval_days=int(row["interval_days"]),
        next_review_date=row["next_review_date"],
        review_count=int(row["review_count"]),
        status=row["status"],
        last_reviewed_at=row["last_reviewed_at"],
        created_at=row["created_at"],
    )


def list_due_weak_points(
    conn: sqlite3.Connection,
    *,
    on_date: date | None = None,
    topic_id: int | None = None,
) -> list[WeakPointRead]:
    """Return active weak points whose next_review_date <= on_date."""
    ref = (on_date or date.today()).isoformat()
    clauses = ["w.status = 'active'", "w.next_review_date <= ?"]
    params: list[object] = [ref]
    if topic_id is not None:
        clauses.append("w.topic_id = ?")
        params.append(topic_id)

    rows = conn.execute(
        f"""
        SELECT w.*, t.name AS topic_name
        FROM weak_points w
        LEFT JOIN course_topics t ON t.id = w.topic_id
        WHERE {' AND '.join(clauses)}
        ORDER BY w.next_review_date ASC, w.interval_step ASC, w.id ASC
        """,
        params,
    ).fetchall()
    return [_row_to_weak_point(r) for r in rows]


def list_weak_points(
    conn: sqlite3.Connection,
    *,
    course_id: int | None = None,
    topic_id: int | None = None,
    status: str | None = None,
) -> list[WeakPointRead]:
    """Return weak points filtered optionally by course_id, topic_id, or status."""
    clauses: list[str] = []
    params: list[object] = []
    if course_id is not None:
        clauses.append("t.course_id = ?")
        params.append(course_id)
    if topic_id is not None:
        clauses.append("w.topic_id = ?")
        params.append(topic_id)
    if status is not None:
        clauses.append("w.status = ?")
        params.append(status)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"""
        SELECT w.*, t.name AS topic_name
        FROM weak_points w
        LEFT JOIN course_topics t ON t.id = w.topic_id
        {where_sql}
        ORDER BY w.status ASC, w.next_review_date ASC, w.id DESC
        """,
        params,
    ).fetchall()
    return [_row_to_weak_point(r) for r in rows]


def _validate_lesson_payload(parsed: dict[str, object]) -> tuple[str, list[QuizQuestion]]:
    exp = parsed.get("explanation")
    raw_qs = parsed.get("questions")
    if not isinstance(exp, str) or len(exp.strip()) < 15:
        raise ValueError("explanation must be a non-empty string")
    if not isinstance(raw_qs, list) or len(raw_qs) < 2:
        raise ValueError("questions must be a list of 2-3 items")
    seen_q: set[str] = set()
    parsed_qs: list[QuizQuestion] = []
    for q in raw_qs[:3]:
        if not isinstance(q, dict) or not q.get("question") or not q.get("expected_answer"):
            continue
        q_text = str(q["question"]).strip()
        a_text = str(q["expected_answer"]).strip()
        key = q_text.lower()
        if key in seen_q:
            continue
        seen_q.add(key)
        parsed_qs.append(QuizQuestion(question=q_text, expected_answer=a_text))
    if len(parsed_qs) < 2:
        raise ValueError("need at least 2 distinct quiz questions with expected_answer")
    return exp.strip(), parsed_qs


def _fallback_lesson(course_name: str, topic_name: str) -> tuple[str, list[QuizQuestion]]:
    explanation = (
        f"{topic_name} ({course_name}): Start from the core problem it solves, trace inputs to outputs "
        f"step by step, and verify one concrete small example by hand before memorizing formulas."
    )
    questions = [
        QuizQuestion(
            question=f"In one or two sentences, what core problem does '{topic_name}' solve and how does it work?",
            expected_answer=f"{topic_name} core problem definition inputs outputs mechanism",
        ),
        QuizQuestion(
            question=f"Give one concrete example of '{topic_name}' and state what happens if a key assumption fails.",
            expected_answer=f"concrete example of {topic_name} and edge case assumption failure",
        ),
    ]
    return explanation, questions


async def start_teaching_session(
    conn: sqlite3.Connection,
    payload: TeachStartRequest,
    ollama_client: OllamaClient | None,
) -> TeachingSessionRead:
    """Resolve a topic, generate first-principles explanation + 2-3 quiz questions, and surface due reviews."""
    if payload.topic_id is not None:
        topic = conn.execute(
            """
            SELECT t.*, c.code AS course_code, c.name AS course_name
            FROM course_topics t
            JOIN courses c ON c.id = t.course_id
            WHERE t.id = ?
            """,
            (payload.topic_id,),
        ).fetchone()
        if topic is None:
            raise NotFoundError(f"Course topic {payload.topic_id} not found.")
    else:
        assert payload.course_id is not None and payload.topic_name is not None
        course = conn.execute("SELECT * FROM courses WHERE id = ?", (payload.course_id,)).fetchone()
        if course is None:
            raise NotFoundError(f"Course {payload.course_id} not found.")
        t_name = payload.topic_name.strip()
        existing = conn.execute(
            "SELECT * FROM course_topics WHERE course_id = ? AND LOWER(name) = LOWER(?)",
            (payload.course_id, t_name),
        ).fetchone()
        now = _utc_now_iso()
        if existing is None:
            cursor = conn.execute(
                """
                INSERT INTO course_topics (course_id, name, order_index, estimated_minutes, mastery_level, notes, created_at, updated_at)
                VALUES (?, ?, 0, 45, 0, '', ?, ?)
                """,
                (payload.course_id, t_name, now, now),
            )
            t_id = cursor.lastrowid
        else:
            t_id = existing["id"]
        topic = conn.execute(
            """
            SELECT t.*, c.code AS course_code, c.name AS course_name
            FROM course_topics t
            JOIN courses c ON c.id = t.course_id
            WHERE t.id = ?
            """,
            (t_id,),
        ).fetchone()

    topic_id = int(topic["id"])
    topic_name = str(topic["name"])
    course_label = f"{topic['course_code']} {topic['course_name']}"

    explanation: str | None = None
    questions: list[QuizQuestion] = []
    source = "fallback"

    if ollama_client is not None:
        try:
            teach_client = client_for_feature(ollama_client, "teach")
            if hasattr(teach_client, "resolve_available_model"):
                resolved = await teach_client.resolve_available_model(teach_client.model)
                teach_client = teach_client.for_feature("teach", resolved_model=resolved)
            lesson = await call_json_with_repair(
                teach_client,
                [
                    {
                        "role": "system",
                        "content": (
                            "You are a concise first-principles college teacher. Return strict JSON only with keys "
                            "'explanation' (simple first-principles explanation with 1 concrete example, <= 180 words) and "
                            "'questions' (list of 2-3 distinct objects with 'question' and 'expected_answer')."
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"Teach topic '{topic_name}' from course '{course_label}'.",
                    },
                ],
                _validate_lesson_payload,
                '{"explanation": "string", "questions": [{"question": "string", "expected_answer": "string"}, {"question": "string", "expected_answer": "string"}]}',
            )
            if lesson is not None:
                explanation, questions = lesson
                source = "ollama"
        except OllamaUnavailableError:
            pass

    if explanation is None or not questions:
        explanation, questions = _fallback_lesson(course_label, topic_name)
        source = "fallback"

    now = _utc_now_iso()
    cursor = conn.execute(
        """
        INSERT INTO teaching_sessions (topic_id, topic_name, explanation, quiz_json, source, status, created_at)
        VALUES (?, ?, ?, ?, ?, 'awaiting_answers', ?)
        """,
        (
            topic_id,
            topic_name,
            explanation,
            json.dumps([q.model_dump() for q in questions]),
            source,
            now,
        ),
    )
    due = list_due_weak_points(conn, topic_id=topic_id)
    return TeachingSessionRead(
        id=int(cursor.lastrowid),
        topic_id=topic_id,
        topic_name=topic_name,
        explanation=explanation,
        questions=questions,
        due_weak_points=due,
        source=source,
        status="awaiting_answers",
        created_at=now,
    )


def _heuristic_grade(student_answer: str, expected_answer: str) -> tuple[bool, str]:
    ans_tokens = set(_WORD_RE.findall(student_answer.lower()))
    exp_tokens = {w for w in _WORD_RE.findall(expected_answer.lower()) if len(w) >= 3}
    if not ans_tokens:
        return False, "No answer provided."
    if not exp_tokens:
        return len(student_answer.strip()) >= 10, "Evaluated response completeness."
    overlap = len(ans_tokens & exp_tokens) / len(exp_tokens)
    is_correct = overlap >= 0.35
    if is_correct:
        return True, "Core concept covered."
    return False, f"Gap detected: review key point '{expected_answer}'."


async def submit_teaching_session(
    conn: sqlite3.Connection,
    session_id: int,
    payload: TeachSubmitRequest,
    ollama_client: OllamaClient | None,
) -> TeachSubmitResponse:
    """Grade quiz answers, update topic mastery, and schedule wrong answers at 1 day."""
    session = conn.execute("SELECT * FROM teaching_sessions WHERE id = ?", (session_id,)).fetchone()
    if session is None:
        raise NotFoundError(f"Teaching session {session_id} not found.")

    questions = [QuizQuestion(**q) for q in json.loads(session["quiz_json"])]
    if len(payload.answers) != len(questions):
        raise ValidationDomainError(
            f"Expected {len(questions)} answer(s) for this quiz, received {len(payload.answers)}."
        )
    if payload.grades is not None and len(payload.grades) != len(questions):
        raise ValidationDomainError(
            f"grades length ({len(payload.grades)}) must match question count ({len(questions)})."
        )

    evaluations: list[QuizEvaluationItem] = []
    if payload.grades is not None:
        for q, ans, grade in zip(questions, payload.answers, payload.grades):
            feedback = (
                "Correct." if grade else f"Incorrect. Focus on: {q.expected_answer}"
            )
            evaluations.append(
                QuizEvaluationItem(
                    question=q.question,
                    student_answer=ans.strip(),
                    expected_answer=q.expected_answer,
                    is_correct=grade,
                    feedback=feedback,
                )
            )
    else:
        llm_evals: list[tuple[bool, str]] | None = None
        if ollama_client is not None:
            try:
                prompt_items = [
                    {
                        "question": q.question,
                        "expected": q.expected_answer,
                        "student_answer": ans.strip(),
                    }
                    for q, ans in zip(questions, payload.answers)
                ]
                def _validate_evals(parsed: dict[str, object]) -> list[tuple[bool, str]]:
                    raw_res = parsed.get("results")
                    if not isinstance(raw_res, list) or len(raw_res) != len(questions):
                        raise ValueError(f"results must have length {len(questions)}")
                    out: list[tuple[bool, str]] = []
                    for r in raw_res:
                        if not isinstance(r, dict) or "is_correct" not in r:
                            raise ValueError("each item requires boolean is_correct and feedback")
                        out.append((bool(r["is_correct"]), str(r.get("feedback", "")).strip() or "Reviewed."))
                    return out

                quiz_client = client_for_feature(ollama_client, "quiz")
                llm_evals = await call_json_with_repair(
                    quiz_client,
                    [
                        {
                            "role": "system",
                            "content": (
                                "Grade the student's quiz answers strictly. Return JSON: "
                                '{"results": [{"is_correct": bool, "feedback": "1-sentence gap fix"}]}'
                            ),
                        },
                        {"role": "user", "content": json.dumps(prompt_items)},
                    ],
                    _validate_evals,
                    '{"results": [{"is_correct": true, "feedback": "string"}]}',
                )
            except OllamaUnavailableError:
                llm_evals = None

        for idx, (q, ans) in enumerate(zip(questions, payload.answers)):
            if llm_evals is not None:
                is_ok, fb = llm_evals[idx]
            else:
                is_ok, fb = _heuristic_grade(ans, q.expected_answer)
            evaluations.append(
                QuizEvaluationItem(
                    question=q.question,
                    student_answer=ans.strip(),
                    expected_answer=q.expected_answer,
                    is_correct=is_ok,
                    feedback=fb,
                )
            )

    ref_date = payload.review_date or date.today()
    first_review_date = (ref_date + timedelta(days=SPACED_INTERVALS_DAYS[0])).isoformat()
    now = _utc_now_iso()
    topic_id = int(session["topic_id"])

    scheduled_weak_points: list[WeakPointRead] = []
    for item in evaluations:
        if item.is_correct:
            continue
        cursor = conn.execute(
            """
            INSERT INTO weak_points (
                topic_id, session_id, question, student_answer, expected_answer,
                gap_explanation, interval_step, interval_days, next_review_date,
                review_count, status, last_reviewed_at, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, 0, 'active', NULL, ?)
            """,
            (
                topic_id,
                session_id,
                item.question,
                item.student_answer,
                item.expected_answer,
                item.feedback,
                SPACED_INTERVALS_DAYS[0],
                first_review_date,
                now,
            ),
        )
        wp_row = conn.execute(
            """
            SELECT w.*, t.name AS topic_name
            FROM weak_points w JOIN course_topics t ON t.id = w.topic_id
            WHERE w.id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()
        scheduled_weak_points.append(_row_to_weak_point(wp_row))

    score = sum(1 for e in evaluations if e.is_correct)
    total = len(evaluations)
    new_mastery = round((score / total) * 100) if total > 0 else 0

    conn.execute(
        "UPDATE course_topics SET mastery_level = ?, updated_at = ? WHERE id = ?",
        (new_mastery, now, topic_id),
    )
    conn.execute(
        "UPDATE teaching_sessions SET status = 'completed', completed_at = ? WHERE id = ?",
        (now, session_id),
    )

    return TeachSubmitResponse(
        session_id=session_id,
        topic_id=topic_id,
        topic_name=str(session["topic_name"]),
        score=score,
        total_questions=total,
        new_mastery_level=new_mastery,
        evaluations=evaluations,
        scheduled_weak_points=scheduled_weak_points,
    )


def review_weak_point(
    conn: sqlite3.Connection,
    weak_point_id: int,
    payload: WeakPointReviewRequest,
) -> WeakPointRead:
    """Advance or reset a weak point along the 1, 3, 7, 21-day spaced repetition schedule."""
    existing = conn.execute("SELECT * FROM weak_points WHERE id = ?", (weak_point_id,)).fetchone()
    if existing is None:
        raise NotFoundError(f"Weak point {weak_point_id} not found.")

    ref_date = payload.review_date or date.today()
    next_step, interval_days, new_status = next_spaced_interval(
        int(existing["interval_step"]),
        payload.recalled_correctly,
    )
    next_due = (ref_date + timedelta(days=interval_days)).isoformat()
    now = _utc_now_iso()

    conn.execute(
        """
        UPDATE weak_points
        SET student_answer = ?, interval_step = ?, interval_days = ?, next_review_date = ?,
            review_count = review_count + 1, status = ?, last_reviewed_at = ?
        WHERE id = ?
        """,
        (
            payload.student_answer.strip() if payload.student_answer.strip() else existing["student_answer"],
            next_step,
            interval_days,
            next_due,
            new_status,
            now,
            weak_point_id,
        ),
    )
    updated = conn.execute(
        """
        SELECT w.*, t.name AS topic_name
        FROM weak_points w LEFT JOIN course_topics t ON t.id = w.topic_id
        WHERE w.id = ?
        """,
        (weak_point_id,),
    ).fetchone()
    return _row_to_weak_point(updated)
