"""Explicit chatbot-driven assignment executor for Tasks, Study, and Placement."""

from __future__ import annotations

import re
import sqlite3
from datetime import date, timedelta

from pydantic import ValidationError

from app.exceptions import SenseiError
from app.schemas.academics import StudyPlanRequest
from app.schemas.placement import CompanyTrackerCreate, PlacementTopicCreate
from app.schemas.tasks import TaskCreate
from app.services import (
    academics_service,
    placement_coach_service,
    placement_service,
    scheduler_service,
    tasks_service,
)

_INJECTION_GUARD_RE = re.compile(
    r"(?:ignore\s+(?:all\s+)?(?:previous\s+)?instructions|system\s+prompt|drop\s+table|truncate\s+table|delete\s+all)",
    re.IGNORECASE,
)

_EXPLICIT_COMMAND_RE = re.compile(
    r"\b(?:assign|add|create|schedule|set|put|checklist|"
    r"(?:make|build|prepare|give\s+me)\s+(?:a\s+|an\s+|today'?s\s+)?(?:new\s+)?(?:task|tasks|checklist|study\s+task|placement\s+task|todo|daily\s+plan))\b",
    re.IGNORECASE,
)

_TARGET_HINT_RE = re.compile(
    r"\b(?:task|tasks|checklist|todo|study|revise|revision|learn|unit\s*\d|placement|practice|drill|dsa|aptitude|sql|core\s*cs|coding|company|companies|plan)\b",
    re.IGNORECASE,
)

_DURATION_RE = re.compile(
    r"(?:for\s+)?(\d+(?:\.\d+)?)\s*(hours?|hrs?|hr|h|minutes?|mins?|min|m)\b",
    re.IGNORECASE,
)

_ISO_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")

_LEAD_NOISE_RE = re.compile(
    r"^(?:[-*•]\s*|\d+[.)]\s+)?"
    r"(?:please\s+|can\s+you\s+|could\s+you\s+|i\s+want\s+you\s+to\s+)?"
    r"(?:(?:i\s+)?(?:have\s+to|need\s+to|want\s+to|must|will)\s+)?"
    r"(?:assign(?:\s+me)?|add(?:\s+me)?(?:\s+to)?|create(?:\s+me)?|schedule(?:\s+me)?|set(?:\s+me)?|make|prepare|give\s+me|put)\s*"
    r"(?:a\s+|an\s+|the\s+|some\s+|my\s+|today'?s\s+)?"
    r"(?:(?:new\s+)?(?:checklist|task|tasks|study\s+task|placement\s+task|todo)(?:\s+(?:to|for|on|of|with))?\s*)?",
    re.IGNORECASE,
)

_HEADER_COLON_RE = re.compile(
    r"^([^:\n]{3,90}):\s+(.+)$",
    re.DOTALL,
)

_COURSE_ALIASES: tuple[tuple[str, str], ...] = (
    ("IT22609", r"\b(?:it22609|info\s*sec|information\s*security)\b"),
    ("IT22601", r"\b(?:it22601|machine\s*learning|\bml\b)\b"),
    ("IT22602", r"\b(?:it22602|\bnlp\b|natural\s*language)\b"),
    ("PE-II", r"\b(?:pe-?ii|professional\s*elective)\b"),
    ("OE-I", r"\b(?:oe-?i|open\s*elective)\b"),
    ("ML-LAB", r"\b(?:ml-?lab|machine\s*learning\s*lab)\b"),
    ("NLP-LAB", r"\b(?:nlp-?lab|natural\s*language\s*lab)\b"),
    ("MINI-PROJ", r"\b(?:mini-?proj|mini\s*project)\b"),
    ("ICS-NC", r"\b(?:ics-?nc|indian\s*constitution)\b"),
)


def _match_course_code(clause: str, db_courses: list[sqlite3.Row]) -> str | None:
    lower = clause.lower()
    available_codes = {str(r["code"]).upper() for r in db_courses}
    for row in db_courses:
        code = str(row["code"]).upper()
        name = str(row["name"]).lower()
        if code.lower() in lower:
            return code
        if len(name) >= 5 and name in lower:
            return code
    for code, pat in _COURSE_ALIASES:
        if code in available_codes and re.search(pat, lower, re.IGNORECASE):
            return code
    return None


def _parse_minutes(clause: str, default: int = 45) -> int:
    m = _DURATION_RE.search(clause)
    if not m:
        return default
    val = float(m.group(1))
    unit = m.group(2).lower()
    mins = round(val * 60) if unit.startswith("h") else round(val)
    return max(5, min(600, mins))


def _parse_due_date(clause: str, ref_date: date) -> date:
    iso = _ISO_DATE_RE.search(clause)
    if iso:
        try:
            return date.fromisoformat(iso.group(1))
        except ValueError:
            pass
    lower = clause.lower()
    if re.search(r"\b(?:tomorrow|tmrw|tommorow)\b", lower):
        return ref_date + timedelta(days=1)
    if "next week" in lower:
        return ref_date + timedelta(days=7)
    return ref_date


def _parse_priority(clause: str) -> str:
    lower = clause.lower()
    if "urgent" in lower:
        return "urgent"
    if "high" in lower:
        return "high"
    if "low" in lower:
        return "low"
    return "medium"


def _parse_recurrence(clause: str) -> str:
    lower = clause.lower()
    if re.search(r"\b(?:every\s*day|daily)\b", lower):
        return "daily"
    if re.search(r"\b(?:every\s*week|weekly)\b", lower):
        return "weekly"
    return "none"


def _infer_placement_category(clause: str) -> str:
    lower = clause.lower()
    if re.search(r"\b(?:sql|dbms|join|queries|query)\b", lower):
        return "sql"
    if re.search(r"\b(?:aptitude|quant|probability|permutation|ratio|speed)\b", lower):
        return "aptitude"
    if re.search(r"\b(?:core\s*cs|\bos\b|deadlock|paging|\bcn\b|networks|oops)\b", lower):
        return "core_cs"
    if re.search(r"\b(?:hr|behavioral|intro|tell me)\b", lower):
        return "hr"
    if re.search(r"\bcommunication\b", lower):
        return "communication"
    return "dsa"


def _clean_task_title(clause: str, fallback: str, *, max_len: int = 180) -> tuple[str, str]:
    cleaned = clause.strip()
    # Repeatedly strip leading filler/numbering prefixes cleanly ("assign me to i have to ...")
    for _ in range(3):
        next_cleaned = _LEAD_NOISE_RE.sub("", cleaned).strip(" ,.-:;")
        if next_cleaned == cleaned:
            break
        cleaned = next_cleaned
    cleaned = _DURATION_RE.sub("", cleaned)
    cleaned = re.sub(
        r"\b(?:today|tomorrow|tmrw|tommorow|tonight|next\s+week|urgent|high\s+priority|medium\s+priority|low\s+priority)\b",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = _ISO_DATE_RE.sub("", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.-:;")
    if len(cleaned) < 3:
        return fallback[:max_len], ""
    normalized = cleaned[0].upper() + cleaned[1:]
    if len(normalized) <= max_len:
        return normalized, ""
    clipped = normalized[: max_len - 3].rsplit(" ", 1)[0].strip(" ,.-:;")
    if len(clipped) < 10:
        clipped = normalized[: max_len - 3]
    return f"{clipped}...", normalized[:1800]


def _extract_list_header_defaults(
    message: str, ref_date: date
) -> tuple[str, date, str, str, bool]:
    """Extract global due/priority/recurrence defaults & strip list headers before splitting items."""
    text = message.strip()
    header_text = text
    body_text = text
    is_list_mode = bool(re.search(r"\b(?:tasks|checklist|items)\b|\n\s*(?:[-*•]|\d+[.)])\s+", text, re.IGNORECASE))

    m = _HEADER_COLON_RE.match(text)
    if m and _TARGET_HINT_RE.search(m.group(1)):
        header_text = m.group(1)
        body_text = m.group(2).strip()
        is_list_mode = True

    default_due = _parse_due_date(header_text, ref_date)
    default_priority = _parse_priority(header_text)
    default_recurrence = _parse_recurrence(header_text)
    return body_text, default_due, default_priority, default_recurrence, is_list_mode


def _split_clauses(message: str, *, is_list_mode: bool = False) -> list[str]:
    normalized = message.strip()
    if not normalized:
        return []

    # Never break company tracker lines across commas if they contain role/cutoff metadata
    if re.search(r"\bcompany\b.*\b(?:role|cutoff|min\s*cgpa|deadline)\b", normalized, re.IGNORECASE):
        raw_parts = re.split(
            r"(?:\n+|;\s*|(?<!\d)\.\s+|\s+\band\b\s+(?=(?:assign|add|create|schedule|set|make|prepare|give|practice|study|revise|solve)\b))",
            normalized,
            flags=re.IGNORECASE,
        )
        return [p.strip(" .") for p in raw_parts if p and p.strip(" .")]

    # Support bulleted/numbered lists, semicolons, sentences, commas, and `and`/`then`
    comma_pattern = r",\s*" if is_list_mode else r",\s*(?=(?:assign|add|create|schedule|set|make|prepare|give|practice|study|revise|solve|finish|complete|review)\b)"
    and_pattern = (
        r"\s+(?:and(?:\s+also)?|then)\s+"
        if is_list_mode
        else r"\s+\band\b\s+(?=(?:assign|add|create|schedule|set|make|prepare|give|practice|study|revise|solve|finish|complete|review)\b)"
    )
    pattern = rf"(?:\n+|;\s*|(?<!\d)\.\s+|(?:^|\s)(?=\d+[.)]\s+)|(?:^|\n)\s*[-*•]\s+|{comma_pattern}|{and_pattern})"
    parts = re.split(pattern, normalized, flags=re.IGNORECASE)
    cleaned_parts: list[str] = []
    for part in parts:
        item = re.sub(r"^(?:[-*•]\s*|\d+[.)]\s*)", "", (part or "").strip(" ."))
        if len(item) >= 2:
            cleaned_parts.append(item)
    return cleaned_parts


def _has_explicit_assignment_intent(message: str) -> bool:
    text = message.strip()
    if not text or _INJECTION_GUARD_RE.search(text):
        return False
    if not _EXPLICIT_COMMAND_RE.search(text):
        return False
    return bool(_TARGET_HINT_RE.search(text))


def apply_chat_assignments(
    conn: sqlite3.Connection,
    message: str,
    *,
    ref_date: date,
) -> list[dict[str, object]]:
    """
    Parse and execute explicit user commands in chat to assign tasks, study, or placement items.
    Splits multi-item requests into neat individual tasks while honoring header defaults.
    """
    if not _has_explicit_assignment_intent(message):
        return []

    db_courses = conn.execute("SELECT id, code, name FROM courses ORDER BY id ASC").fetchall()
    body_text, default_due, default_priority, default_recurrence, is_list_mode = _extract_list_header_defaults(
        message, ref_date
    )
    clauses = _split_clauses(body_text, is_list_mode=is_list_mode)
    actions: list[dict[str, object]] = []
    created_any_task = False

    def _clause_due(c: str) -> date:
        lower_c = c.lower()
        if _ISO_DATE_RE.search(c) or re.search(r"\b(?:today|tomorrow|tmrw|tommorow|next\s+week)\b", lower_c):
            return _parse_due_date(c, ref_date)
        return default_due

    def _clause_priority(c: str) -> str:
        lower_c = c.lower()
        if re.search(r"\b(?:urgent|high|low)\b", lower_c):
            return _parse_priority(c)
        return default_priority

    def _clause_recurrence(c: str) -> str:
        rec = _parse_recurrence(c)
        return rec if rec != "none" else default_recurrence

    for clause in clauses:
        lower = clause.lower()
        # Skip past-status statements ("I have completed...") unless paired with an explicit assignment verb
        if re.match(r"^\s*(?:i\s+(?:have\s+|already\s+)?(?:completed|finished|done)|already\s+(?:completed|done))\b", lower):
            continue
        # In multi-item list mode, treat every meaningful item as assignable; otherwise require command or target hint
        if not is_list_mode and not (_EXPLICIT_COMMAND_RE.search(clause) or _TARGET_HINT_RE.search(clause)):
            continue

        # 1. Explicit Company Tracker addition
        comp_match = re.search(r"\bcompany\s+([A-Za-z0-9 ._-]{2,60})", clause, re.IGNORECASE)
        if comp_match and any(w in lower for w in ("add", "track", "create", "assign")):
            raw_comp = comp_match.group(1)
            comp_name = re.split(r"\b(?:role|cutoff|min\s*cgpa|deadline|status|ctc)\b", raw_comp, flags=re.IGNORECASE)[0].strip(" ,.-")
            if comp_name:
                role_m = re.search(r"\brole\s+([A-Za-z0-9 /&+.-]{2,60})", clause, re.IGNORECASE)
                role = (
                    re.split(r"\b(?:cutoff|min\s*cgpa|deadline|status|ctc)\b", role_m.group(1), flags=re.IGNORECASE)[0].strip(" ,.-")
                    if role_m
                    else "Software Engineer"
                )
                cgpa_m = re.search(r"(?:cutoff|min\s*cgpa)\s*[:=]?\s*(\d+(?:\.\d+)?)", clause, re.IGNORECASE)
                min_cgpa = float(cgpa_m.group(1)) if cgpa_m else None
                deadline = _parse_due_date(clause, ref_date) if _ISO_DATE_RE.search(clause) or "tomorrow" in lower else None
                company = placement_service.create_company(
                    conn,
                    CompanyTrackerCreate(
                        company_name=comp_name,
                        role=role or "Software Engineer",
                        status="target",
                        min_cgpa=min_cgpa,
                        deadline_date=deadline,
                    ),
                )
                actions.append(
                    {
                        "kind": "company",
                        "summary": f"Added company {company.company_name} ({company.role})",
                        "route": "/placement",
                    }
                )
                continue

        # 2. Daily placement drill generation
        if re.search(r"\b(?:daily\s+placement|placement\s+(?:drill|set)|daily\s+practice\s+set)\b", lower):
            daily_set = placement_coach_service.generate_daily_practice_set(conn, practice_date=ref_date)
            mins = _parse_minutes(clause, default=45)
            task = tasks_service.create_task(
                conn,
                TaskCreate(
                    title="Complete today's 3-part placement drill",
                    course_category="placement",
                    due_date=_clause_due(clause),
                    priority=_clause_priority(clause),
                    estimated_minutes=mins,
                    recurrence=_clause_recurrence(clause),
                ),
            )
            created_any_task = True
            actions.append(
                {
                    "kind": "placement",
                    "summary": f"Generated {daily_set.practice_date} placement drill & Task #{task.id} ({mins}m)",
                    "route": "/placement",
                    "task_id": task.id,
                    "title": task.title,
                    "course_category": task.course_category,
                    "due_date": task.due_date,
                    "estimated_minutes": task.estimated_minutes,
                    "status": task.status,
                }
            )
            continue

        # 3. Study plan generation (when course + "study plan" requested with date/exam)
        matched_course = _match_course_code(clause, db_courses)
        if matched_course and "study plan" in lower:
            course_row = next(r for r in db_courses if str(r["code"]).upper() == matched_course)
            exam_dt = _parse_due_date(clause, ref_date + timedelta(days=21))
            try:
                plan = academics_service.build_backward_study_plan(
                    conn,
                    int(course_row["id"]),
                    StudyPlanRequest(exam_date=exam_dt),
                )
                actions.append(
                    {
                        "kind": "study",
                        "summary": f"Created backward study plan for {plan.course_code} ({len(plan.schedule)} steps)",
                        "route": "/study",
                    }
                )
                continue
            except (SenseiError, ValueError):
                # Fall back to creating a course study task if no exam/topics exist yet for a backward plan.
                pass

        # 4. Placement topic / practice assignment
        if re.search(r"\b(?:placement|dsa|aptitude|sql|core\s*cs|coding|hr|communication|arrays?|trees?|graphs?|dp)\b", lower) and not matched_course:
            mins = _parse_minutes(clause, default=45)
            due = _clause_due(clause)
            cat = _infer_placement_category(clause)
            title, overflow_notes = _clean_task_title(clause, f"Placement {cat.upper()} practice")
            topic_name = title[:140]
            try:
                existing_topic = conn.execute(
                    "SELECT id FROM placement_topics WHERE LOWER(name) = ?",
                    (topic_name.lower(),),
                ).fetchone()
                if existing_topic is None:
                    placement_service.create_topic(
                        conn,
                        PlacementTopicCreate(
                            name=topic_name,
                            category=cat,  # type: ignore[arg-type]
                            proficiency=0,
                            status="learning",
                        ),
                    )
                task = tasks_service.create_task(
                    conn,
                    TaskCreate(
                        title=title,
                        course_category="placement",
                        due_date=due,
                        priority=_clause_priority(clause),
                        estimated_minutes=mins,
                        recurrence=_clause_recurrence(clause),
                        notes=overflow_notes,
                    ),
                )
            except (ValidationError, SenseiError):
                continue
            created_any_task = True
            actions.append(
                {
                    "kind": "placement",
                    "summary": f"Assigned placement task #{task.id}: {task.title} ({mins}m, due {due.isoformat()})",
                    "route": "/placement",
                    "task_id": task.id,
                    "title": task.title,
                    "course_category": task.course_category,
                    "due_date": task.due_date,
                    "estimated_minutes": task.estimated_minutes,
                    "status": task.status,
                }
            )
            continue

        # 5. Study or general task assignment (including arbitrary list items when in list mode)
        if matched_course or is_list_mode or re.search(r"\b(?:study|revise|revision|learn|unit\s*\d|task|tasks|todo|checklist)\b", lower):
            mins = _parse_minutes(clause, default=45)
            due = _clause_due(clause)
            category = matched_course or ("study" if re.search(r"\b(?:study|revise|revision|learn)\b", lower) else "general")
            fallback = f"Study {matched_course}" if matched_course else "Study task"
            title, overflow_notes = _clean_task_title(clause, fallback)
            try:
                task = tasks_service.create_task(
                    conn,
                    TaskCreate(
                        title=title,
                        course_category=category,
                        due_date=due,
                        priority=_clause_priority(clause),
                        estimated_minutes=mins,
                        recurrence=_clause_recurrence(clause),
                        notes=overflow_notes,
                    ),
                )
            except (ValidationError, SenseiError):
                continue
            created_any_task = True
            kind = "study" if matched_course or category == "study" else "task"
            route = "/study" if kind == "study" else "/tasks"
            actions.append(
                {
                    "kind": kind,
                    "summary": f"Assigned [{category}] Task #{task.id}: {task.title} ({mins}m, due {due.isoformat()})",
                    "route": route,
                    "task_id": task.id,
                    "title": task.title,
                    "course_category": task.course_category,
                    "due_date": task.due_date,
                    "estimated_minutes": task.estimated_minutes,
                    "status": task.status,
                }
            )

    if created_any_task:
        scheduler_service.generate_daily_plan(conn, plan_date=ref_date)

    return actions
