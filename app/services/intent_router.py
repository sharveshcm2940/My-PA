"""Rule-first intent router and on-demand context scoping for fast chat responses."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime

from app.config import Settings
from app.services import academics_service, scheduler_service
from app.services.ollama_client import FeatureKind

_GREETING_RE = re.compile(
    r"^\s*(?:hi+|hello+|hey+|yo+|hola|good\s+(?:morning|afternoon|evening)|gm|ge)"
    r"(?:\s+(?:sensei|iduppu\s+azhagi|azhagi|there))?[!.\s?]*$",
    re.IGNORECASE,
)

_NAV_ROUTE_PATTERNS: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    ("Today", "/today", re.compile(r"\b(?:open|go\s+to|show|take\s+me\s+to)\s+(?:the\s+)?today(?:\s+page)?\b", re.IGNORECASE)),
    ("Tasks", "/tasks", re.compile(r"\b(?:open|go\s+to|show|take\s+me\s+to)\s+(?:the\s+)?(?:tasks?|kanban|board)(?:\s+page)?\b", re.IGNORECASE)),
    ("Study", "/study", re.compile(r"\b(?:open|go\s+to|show|take\s+me\s+to)\s+(?:the\s+)?study(?:\s+(?:page|studio|kanban))?\b", re.IGNORECASE)),
    ("Placement", "/placement", re.compile(r"\b(?:open|go\s+to|show|take\s+me\s+to)\s+(?:the\s+)?placement(?:\s+page)?\b", re.IGNORECASE)),
    ("Marks & CGPA", "/marks", re.compile(r"\b(?:open|go\s+to|show|take\s+me\s+to)\s+(?:the\s+)?(?:marks|cgpa|sgpa|grades?)(?:\s+page)?\b", re.IGNORECASE)),
    ("Weekly Review", "/review", re.compile(r"\b(?:open|go\s+to|show|take\s+me\s+to)\s+(?:the\s+)?(?:weekly\s+)?review(?:\s+page)?\b", re.IGNORECASE)),
    ("Settings", "/settings", re.compile(r"\b(?:open|go\s+to|show|take\s+me\s+to)\s+(?:the\s+)?settings(?:\s+page)?\b", re.IGNORECASE)),
    ("Me", "/me", re.compile(r"\b(?:open|go\s+to|show|take\s+me\s+to)\s+(?:my\s+)?(?:profile|me\s+page)\b", re.IGNORECASE)),
)

_ASSIGNMENT_HINT_RE = re.compile(r"\b(?:assign|add|create|schedule|set|put)\b", re.IGNORECASE)
_TASKS_LOOKUP_RE = re.compile(
    r"^\s*(?:what\s+(?:are\s+)?(?:my\s+)?tasks(?:\s+(?:do\s+i\s+have\s+)?today)?|"
    r"(?:show|list)\s+(?:my\s+)?(?:today'?s\s+)?(?:active\s+|pending\s+)?tasks|"
    r"do\s+i\s+have\s+(?:any\s+)?tasks(?:\s+today)?)\s*[?!.\s]*$",
    re.IGNORECASE,
)
_EXAM_LOOKUP_RE = re.compile(
    r"\b(?:when\s+is\s+(?:my\s+)?(?:next\s+|upcoming\s+)?(?:[a-z]{2,5}\d{3,5}\s+)?exam|"
    r"next\s+exam|upcoming\s+exams?|exam\s+dates?)\b",
    re.IGNORECASE,
)
_CGPA_LOOKUP_RE = re.compile(
    r"\b(?:what\s+is\s+my\s+(?:current\s+|recorded\s+)?cgpa|what'?s\s+my\s+cgpa|"
    r"what\s+(?:were|are)\s+my\s+sem(?:ester)?(?:\s+\d+(?:\s*(?:and|,|&)\s*sem(?:ester)?\s*\d+)*)?\s+sgpa|"
    r"show\s+(?:my\s+)?(?:cgpa|sgpa|semester\s+records))\b",
    re.IGNORECASE,
)
_TARGET_SGPA_RE = re.compile(
    r"\b(?:what|how\s+much)\s+(?:sgpa|gpa|marks)\s+(?:do\s+i\s+need|required|to\s+(?:reach|hit|get))\b|"
    r"\bneeded\s+(?:sgpa|marks)\s+for\s+\d",
    re.IGNORECASE,
)
_ATTENDANCE_RE = re.compile(r"\b(?:my\s+)?attendance\b", re.IGNORECASE)
_STREAK_RE = re.compile(r"\b(?:my\s+)?(?:study\s+)?streak\b", re.IGNORECASE)
_NOTIFICATION_TEXT_RE = re.compile(
    r"\b(?:notification\s+text|morning\s+plan\s+notification|evening\s+check-?in\s+prompt)\b",
    re.IGNORECASE,
)

_CUTOFF_CHECK_RE = re.compile(r"(?:cutoff|eligible|eligibility).*?(\d(?:\.\d{1,3})?)|(\d(?:\.\d{1,3})?)\s*cgpa\s*cutoff", re.IGNORECASE)
_TIME_MINS_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(hours?|hrs?|hr|h|minutes?|mins?|min|m)\b", re.IGNORECASE)

_COURSE_KEYWORDS: tuple[tuple[str, str], ...] = (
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


@dataclass(slots=True)
class FastIntentReply:
    """Immediate deterministic response handled completely in Python without calling Ollama."""

    intent: str
    reply_text: str
    actions: list[dict[str, str]] = field(default_factory=list)


@dataclass(slots=True)
class ContextScope:
    """On-demand context flags and precomputed numbers for LLM calls."""

    include_academics: bool = True
    compact_academics: bool = False
    course_filter_codes: set[str] = field(default_factory=set)
    unit_filter: str | None = None
    include_syllabus_details: bool = False
    include_tasks: bool = True
    include_completed_tasks: bool = False
    include_placement: bool = True
    include_plan_review: bool = False
    needs_memory: bool = False
    feature_kind: FeatureKind = "chat"
    concise_factual_mode: bool = False
    precomputed_facts: list[str] = field(default_factory=list)


def _get_profile_and_cgpa(
    conn: sqlite3.Connection, user_id: int | None
) -> tuple[sqlite3.Row | None, float | None, academics_service.CGPASummary]:
    profile = None
    if user_id is not None:
        profile = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if profile is None:
        profile = conn.execute("SELECT * FROM users ORDER BY onboarding_completed DESC, id DESC LIMIT 1").fetchone()
    official = (
        float(profile["current_cgpa"])
        if profile is not None and profile["current_cgpa"] is not None
        else None
    )
    summary = academics_service.get_cgpa_summary_from_db(conn, official_cgpa=official)
    effective = (
        summary.official_cgpa
        if summary.official_cgpa is not None
        else (summary.recorded_cgpa_3dp if summary.recorded_cgpa_3dp is not None else summary.recorded_cgpa)
    )
    return profile, effective, summary


def _extract_named_courses(lower: str, conn: sqlite3.Connection) -> set[str]:
    matched: set[str] = set()
    rows = conn.execute("SELECT code, name FROM courses").fetchall()
    for r in rows:
        code = str(r["code"]).upper()
        name = str(r["name"]).lower()
        if code.lower() in lower or (len(name) >= 6 and name in lower):
            matched.add(code)
    for code, pat in _COURSE_KEYWORDS:
        if re.search(pat, lower, re.IGNORECASE):
            matched.add(code)
    return matched


def route_fast_intent(
    conn: sqlite3.Connection,
    message: str,
    settings: Settings,
    *,
    user_id: int | None = None,
    ref_date: date | None = None,
    think_harder: bool = False,
) -> FastIntentReply | None:
    """
    Resolve simple, deterministic user queries directly in Python (< 10 ms) without invoking Ollama.
    Returns None when the message needs LLM reasoning, teaching, mentoring, or multi-step planning.
    """
    if think_harder:
        return None
    text = message.strip()
    lower = text.lower()
    today = ref_date or datetime.now(scheduler_service.get_tz(settings.timezone)).date()

    # Never shortcut explicit assignments or complex multi-question / coaching prompts
    if _ASSIGNMENT_HINT_RE.search(lower) and re.search(
        r"\b(?:task|study|placement|company|practice|topic|drill|unit)\b", lower
    ):
        return None
    if re.search(r"\b(?:explain|teach|quiz|hint|stuck|procrastinat|what\s+should\s+i\s+do|missed)\b", lower):
        return None

    # 1. Greetings
    if _GREETING_RE.match(text):
        profile, _, _ = _get_profile_and_cgpa(conn, user_id)
        name = str(profile["name"]).split()[0] if profile and profile["name"] else "there"
        active_cnt = int(
            conn.execute("SELECT COUNT(*) FROM tasks WHERE status IN ('pending', 'in_progress', 'missed')").fetchone()[0]
        )
        exam_row = conn.execute(
            """
            SELECT c.code, a.title, a.exam_date
            FROM assessments a JOIN courses c ON c.id = a.course_id
            WHERE a.status = 'upcoming' AND a.exam_date IS NOT NULL
            ORDER BY a.exam_date ASC LIMIT 1
            """
        ).fetchone()
        bits = [f"Hey {name}. You have {active_cnt} active task(s) queued."]
        if exam_row is not None:
            days = (date.fromisoformat(exam_row["exam_date"]) - today).days
            bits.append(f"Next exam: {exam_row['code']} {exam_row['title']} in {days} day(s) ({exam_row['exam_date']}).")
        bits.append("What are we tackling?")
        return FastIntentReply(intent="greeting", reply_text=" ".join(bits))

    # 2. Simple navigation
    for label, route, pat in _NAV_ROUTE_PATTERNS:
        if pat.search(text):
            return FastIntentReply(
                intent="navigation",
                reply_text=f"Opening {label} ({route}).",
                actions=[{"kind": "navigate", "summary": f"Open {label}", "route": route}],
            )

    # Guard: if query combines multiple distinct domains ("SGPAs, marks, tasks, and Zeta cutoff"), let LLM synthesize cleanly
    domain_hits = sum([
        bool(re.search(r"\b(?:cgpa|sgpa|marks|sem\s*\d|exam)\b", lower)),
        bool(re.search(r"\btasks?\b", lower)),
        bool(re.search(r"\b(?:cutoff|company|companies|placement|mock)\b", lower)),
    ])
    if domain_hits >= 2:
        return None

    # 3. Attendance (not tracked -> honest missing statement)
    if _ATTENDANCE_RE.search(text):
        return FastIntentReply(
            intent="attendance",
            reply_text="I don't have your attendance records stored in Sensei yet. Share your subject attendance percentages if you want me to track a shortage risk.",
        )

    # 4. Streak lookup
    if _STREAK_RE.search(text):
        streak = scheduler_service.get_study_streak(
            conn, reference_date=today, timezone_name=settings.timezone
        )
        return FastIntentReply(
            intent="streak",
            reply_text=(
                f"Current study streak: {streak.current_streak_days} day(s). "
                f"Longest recorded streak: {streak.longest_streak_days} day(s) "
                f"({streak.completed_today} completed today, {streak.completed_this_week} this week)."
            ),
        )

    # 5. Notification text preview
    if _NOTIFICATION_TEXT_RE.search(text):
        if "evening" in lower:
            rev = scheduler_service.generate_evening_review(conn, review_date=today)
            return FastIntentReply(intent="notification_text", reply_text=rev.prompt_text)
        plan = scheduler_service.generate_daily_plan(conn, plan_date=today, free_hours=settings.daily_study_budget_minutes / 60.0)
        return FastIntentReply(intent="notification_text", reply_text=plan.summary_text)

    # 6. Today's tasks lookup
    if _TASKS_LOOKUP_RE.match(text):
        rows = conn.execute(
            """
            SELECT title, course_category, due_date, priority, estimated_minutes, status
            FROM tasks
            WHERE status IN ('pending', 'in_progress', 'missed')
            ORDER BY CASE status WHEN 'missed' THEN 0 WHEN 'in_progress' THEN 1 ELSE 2 END,
                     CASE WHEN due_date IS NULL THEN 1 ELSE 0 END,
                     due_date ASC
            LIMIT 8
            """
        ).fetchall()
        if not rows:
            return FastIntentReply(
                intent="todays_tasks",
                reply_text="You have 0 active tasks right now. Tell me what to assign or add one on the Tasks Kanban board.",
            )
        lines = [f"Active tasks ({len(rows)}):"]
        for i, r in enumerate(rows, start=1):
            lines.append(
                f"{i}. {r['title']} ({r['course_category']}, {r['estimated_minutes']}m, due {r['due_date'] or 'backlog'}, {r['status']})"
            )
        return FastIntentReply(intent="todays_tasks", reply_text="\n".join(lines))

    # 7. Next exam lookup
    if _EXAM_LOOKUP_RE.search(text):
        named = _extract_named_courses(lower, conn)
        if named:
            code = min(named)
            row = conn.execute(
                """
                SELECT c.code, c.name, a.title, a.exam_date, a.weightage
                FROM assessments a JOIN courses c ON c.id = a.course_id
                WHERE UPPER(c.code) = ? AND a.status = 'upcoming' AND a.exam_date IS NOT NULL
                ORDER BY a.exam_date ASC LIMIT 1
                """,
                (code,),
            ).fetchone()
            if row is None:
                return FastIntentReply(
                    intent="next_exam",
                    reply_text=f"I don't have an upcoming exam date recorded for {code} yet. Add it in Marks & CGPA.",
                )
            days = (date.fromisoformat(row["exam_date"]) - today).days
            return FastIntentReply(
                intent="next_exam",
                reply_text=(
                    f"Your {row['code']} ({row['name']}) {row['title']} is on {row['exam_date']} "
                    f"({days} day(s) away, {row['weightage']:g}% weightage)."
                ),
            )

        rows = conn.execute(
            """
            SELECT c.code, a.title, a.exam_date, a.weightage
            FROM assessments a JOIN courses c ON c.id = a.course_id
            WHERE a.status = 'upcoming' AND a.exam_date IS NOT NULL
            ORDER BY a.exam_date ASC LIMIT 3
            """
        ).fetchall()
        if not rows:
            return FastIntentReply(
                intent="next_exam",
                reply_text="I don't have any upcoming exam dates recorded yet. Add your exam schedule under Marks & CGPA.",
            )
        top = rows[0]
        days = (date.fromisoformat(top["exam_date"]) - today).days
        return FastIntentReply(
            intent="next_exam",
            reply_text=f"Your next upcoming exam is {top['code']} — {top['title']} on {top['exam_date']} ({days} day(s) left, {top['weightage']:g}% weight).",
        )

    # 8. Target SGPA / needed marks calculation
    if _TARGET_SGPA_RE.search(text):
        target_match = re.search(r"(?:reach|get|hit|for)\s+(\d+(?:\.\d{1,3})?)", lower)
        if target_match:
            target_val = float(target_match.group(1))
            if 0.0 <= target_val <= 10.0:
                _, effective_cgpa, summary = _get_profile_and_cgpa(conn, user_id)
                sem_match = re.search(r"sem(?:ester)?\s*(\d+)", lower)
                courses = academics_service.list_courses(conn)
                if sem_match:
                    target_sem = int(sem_match.group(1))
                    up_credits = sum(float(c.credits) for c in courses if c.semester == target_sem)
                else:
                    target_sem = max((c.semester for c in courses), default=6)
                    up_credits = sum(float(c.credits) for c in courses if c.status == "ongoing")
                    if up_credits <= 0:
                        up_credits = sum(float(c.credits) for c in courses if c.semester == target_sem)
                if effective_cgpa is not None and summary.completed_credits > 0 and up_credits > 0:
                    req = academics_service.calculate_required_sgpa(
                        current_cgpa=float(effective_cgpa),
                        completed_credits=float(summary.completed_credits),
                        upcoming_credits=up_credits,
                        target_cgpa=target_val,
                    )
                    if req.is_feasible:
                        return FastIntentReply(
                            intent="needed_sgpa",
                            reply_text=(
                                f"To reach {req.target_cgpa} CGPA from {req.current_cgpa} "
                                f"({req.completed_credits:g} credits) across {req.upcoming_credits:g} credits in Sem {target_sem}, "
                                f"you need an SGPA of {req.required_sgpa}."
                            ),
                        )
                    return FastIntentReply(
                        intent="needed_sgpa",
                        reply_text=(
                            f"Reaching {req.target_cgpa} CGPA in one semester is not possible: from {req.current_cgpa} "
                            f"({req.completed_credits:g} cr) across {req.upcoming_credits:g} cr it would require {req.required_sgpa} SGPA "
                            f"(maximum possible is {req.max_possible_cgpa} CGPA at 10.0 SGPA)."
                        ),
                    )

    # 9. CGPA / Semester SGPA lookup
    if _CGPA_LOOKUP_RE.search(text):
        _, effective_cgpa, summary = _get_profile_and_cgpa(conn, user_id)
        if effective_cgpa is None and not summary.semesters:
            return FastIntentReply(
                intent="cgpa_lookup",
                reply_text="I don't have your semester SGPA or CGPA records yet. Add them in Marks & CGPA.",
            )
        sem_nums = [int(n) for n in re.findall(r"sem(?:ester)?\s*(\d+)", lower)]
        if sem_nums:
            by_sem = {s.semester: s for s in summary.semesters}
            parts = []
            for sn in sem_nums:
                if sn in by_sem:
                    parts.append(f"Sem {sn}: {by_sem[sn].sgpa:g} ({by_sem[sn].credits:g} cr)")
                else:
                    parts.append(f"Sem {sn}: not recorded")
            parts.append(f"Current CGPA: {effective_cgpa}")
            return FastIntentReply(intent="cgpa_lookup", reply_text=" | ".join(parts) + ".")

        sems_str = ", ".join(f"Sem {s.semester}: {s.sgpa:g}" for s in summary.semesters)
        return FastIntentReply(
            intent="cgpa_lookup",
            reply_text=(
                f"Your current CGPA is {effective_cgpa} across {summary.completed_credits:g} completed credits"
                + (f" ({sems_str})." if sems_str else ".")
            ),
        )

    return None


def analyze_chat_context_scope(
    conn: sqlite3.Connection,
    message: str,
    *,
    user_id: int | None = None,
    ref_date: date | None = None,
    has_memories_stored: bool = False,
) -> ContextScope:
    """Determine minimal context sections, feature model routing, and precomputed facts for `message`."""
    lower = message.lower().strip()
    scope = ContextScope()

    # Determine feature model/token cap
    if re.search(
        r"\b(?:explain|teach|understand|define|how\s+does|how\s+do|difference\s+between|"
        r"what\s+is\s+(?:a|an|the)?\s*[a-z0-9-]+)\b",
        lower,
    ) and not re.search(r"\b(?:cgpa|sgpa|attendance|streak)\b", lower):
        scope.feature_kind = "teach"
    elif re.search(r"\b(?:quiz\s+me|test\s+me)\b", lower):
        scope.feature_kind = "quiz"
    elif re.search(r"\b(?:what\s+should\s+i\s+do|plan\s+my|missed\s+my\s+task|next\s+1-3\s+actions)\b", lower):
        scope.feature_kind = "plan"
    else:
        scope.feature_kind = "chat"

    mentions_academics = bool(
        re.search(
            r"\b(?:cgpa|sgpa|gpa|marks?|grade|fat|internal|credits?|sem(?:ester)?|exam|exams|"
            r"syllabus|portions?|units?|course|courses|subject|subjects|svce|cutoffs?|backlog|pass)\b",
            lower,
        )
    )
    named_courses = _extract_named_courses(lower, conn)
    if named_courses:
        mentions_academics = True
    mentions_syllabus = bool(re.search(r"\b(?:syllabus|portion|portions|unit\s*\d|activity|activities)\b", lower))
    unit_match = re.search(r"\bunit\s*[-:#]?\s*(\d+)\b", lower)
    if unit_match:
        scope.unit_filter = f"unit {unit_match.group(1)}"
    mentions_tasks = bool(
        re.search(
            r"\b(?:tasks?|todo|to-do|due|deadline|overdue|slipped?|missed|today|schedule|"
            r"what\s+should\s+i\s+do|free|minutes?|hours?|priority|plan|procrastinat|stuck)\b",
            lower,
        )
    )
    mentions_placement = bool(
        re.search(
            r"\b(?:placement|company|companies|cutoff|eligible|eligibility|role|interview|"
            r"mock|dsa|aptitude|sql|core\s*cs|resume|offer|oa|prep|coding|march\s*2027|zeta)\b",
            lower,
        )
    )
    mentions_completed = bool(re.search(r"\b(?:completed|finished|done|history|past|recent|all\s+tasks)\b", lower))
    mentions_mentor = bool(re.search(r"\b(?:stuck|procrastinat|worried|scared|behind|avoid|missed)\b", lower))

    is_pure_concept_question = (
        scope.feature_kind == "teach"
        and not mentions_tasks
        and not mentions_placement
        and not mentions_syllabus
        and not named_courses
        and not re.search(r"\b(?:my\s+|cgpa|sgpa|marks|exam|cutoff)\b", lower)
    )

    if is_pure_concept_question:
        scope.include_academics = False
        scope.include_tasks = False
        scope.include_placement = False
        scope.include_syllabus_details = False
        scope.include_plan_review = False
        scope.needs_memory = False
        return scope

    # Check if query is focused narrowly on one domain
    cutoff_m = _CUTOFF_CHECK_RE.search(lower)
    domain_count = sum([mentions_academics, mentions_tasks, mentions_placement])
    any_explicit_domain = domain_count > 0 or mentions_mentor
    if any_explicit_domain:
        is_broad_plan = scope.feature_kind == "plan" and "missed" not in lower
        scope.include_academics = (mentions_academics or is_broad_plan) and not ("missed" in lower and not mentions_academics)
        # Use compact academic header unless explicitly asking for full course breakdown/syllabus/CGPA table
        wants_full_acad = bool(
            re.search(r"\b(?:all\s+courses|syllabus|portions?|unit|credits?|sem(?:ester)?\s*\d+\s*[-–]\s*\d+|semesters?)\b", lower)
        )
        scope.compact_academics = scope.include_academics and (bool(cutoff_m) or not wants_full_acad)
        scope.include_tasks = mentions_tasks or mentions_mentor or is_broad_plan
        scope.include_placement = mentions_placement or (is_broad_plan and not named_courses and not cutoff_m)
        scope.include_syllabus_details = mentions_syllabus
        scope.include_completed_tasks = mentions_completed or (domain_count >= 2 and mentions_tasks)
        scope.include_plan_review = False
        if len(named_courses) == 1 and not re.search(r"\b(?:all\s+courses|cgpa|sgpa|sem\s*\d|exam\s*plan)\b", lower):
            scope.course_filter_codes = named_courses
    else:
        scope.include_academics = True
        scope.compact_academics = True
        scope.include_tasks = True
        scope.include_placement = False

    # Cutoff eligibility mixed check -> precompute exact eligibility gap!
    if cutoff_m:
        scope.concise_factual_mode = True
        cutoff_val = float(cutoff_m.group(1) or cutoff_m.group(2))
        _, effective_cgpa, _ = _get_profile_and_cgpa(conn, user_id)
        if effective_cgpa is not None:
            diff = round(cutoff_val - float(effective_cgpa), 3)
            eligible = float(effective_cgpa) >= cutoff_val
            if eligible:
                scope.precomputed_facts.append(
                    f"Confirmed Eligibility Result: Student CGPA is {effective_cgpa}. Cutoff is {cutoff_val}. ELIGIBLE."
                )
            else:
                scope.precomputed_facts.append(
                    f"Confirmed Eligibility Result: Student CGPA is {effective_cgpa}. Cutoff is {cutoff_val}. NOT eligible (short by {diff}). State 7.103 or {effective_cgpa} and {diff} directly in 1 short sentence."
                )

    # Planning with explicit free minutes/hours -> precompute ranked fit!
    if scope.feature_kind == "plan":
        time_m = _TIME_MINS_RE.search(lower)
        budget_mins = None
        if time_m:
            val = float(time_m.group(1))
            unit = time_m.group(2).lower()
            budget_mins = max(15, round(val * 60) if unit.startswith("h") else round(val))
        today = ref_date or datetime.now(scheduler_service.get_tz("Asia/Kolkata")).date()
        plan = scheduler_service.generate_daily_plan(
            conn,
            plan_date=today,
            free_hours=(budget_mins / 60.0) if budget_mins else 4.0,
        )
        top_items = plan.must_do[:3]
        if top_items:
            ranked_str = "; ".join(
                f"{idx + 1}. {it.title} ({it.estimated_minutes}m, {it.course_category})"
                for idx, it in enumerate(top_items)
            )
            scope.precomputed_facts.append(
                f"Pre-ranked top actions fitting {plan.budget_minutes}m budget: {ranked_str}"
            )

    # Retrieve memories ONLY when stored AND the query plausibly references notes/history/goals/plans
    if has_memories_stored:
        memory_cue = bool(
            re.search(
                r"\b(?:remember|note|notes|earlier|last\s+time|previous|summary|goal|goals|background|"
                r"baseline|placement\s+timeline|march\s*2027|what\s+should\s+i\s+do|stuck|procrastinat|"
                r"missed|recommend|advice)\b",
                lower,
            )
        )
        scope.needs_memory = memory_cue
    else:
        scope.needs_memory = False

    return scope
