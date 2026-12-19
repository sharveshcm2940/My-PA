"""Brain dump extractor: LLM JSON extraction with 1-shot repair + deterministic rule-based splitter."""

from __future__ import annotations

import re
import sqlite3
from datetime import date, timedelta
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.exceptions import SenseiError
from app.schemas.tasks import (
    BrainDumpConfirmRequest,
    BrainDumpConfirmResponse,
    BrainDumpItemDraft,
    BrainDumpParseResponse,
    TaskCreate,
    TaskPriority,
    TaskRead,
)
from app.services import scheduler_service, tasks_service
from app.services.ollama_client import OllamaClient, extract_json_object

_EMPTY_OR_VAGUE_RE = re.compile(
    r"^(?:do\s+stuff|some\s+(?:stuff|things|tasks?|work)|something|anything|everything|"
    r"stuff|things|tasks?|work|study|"
    r"(?:maybe\s+|just\s+)?(?:study|do|work\s+on|finish|complete|handle)\s+(?:something|some\s+(?:stuff|things|work|tasks?)|stuff|things|anything)(?:\s+(?:later|today|tomorrow|soon))?|"
    r"maybe\s+study|help(?:\s+me)?|idk|i\s+don'?t\s+know|nothing|whatever|todo|pending|misc|random)[!.\s?]*$",
    re.IGNORECASE,
)

_QUESTION_START_RE = re.compile(
    r"^\s*(?:what|when|where|why|how|who|which|is|are|am|was|were|do|does|did|can|could|would|should|will|explain|teach|quiz|tell\s+me|show\s+me|give\s+me\s+(?:advice|hint|a\s+hint|the\s+solution|feedback))\b",
    re.IGNORECASE,
)

_TASK_ACTION_HINT_RE = re.compile(
    r"\b(?:finish|complete|solve|fix|call|revise|study|read|write|practice|practise|"
    r"prepare|review|submit|email|mail|send|clean|buy|watch|code|implement|debug|test|"
    r"learn|upload|update|meet|plan|draft|make|build|check|pay|pack|book|print|"
    r"unit\s*\d+|sets?|problems?|assignment|record|lab|resume|project|exam|notes|"
    r"mudikanum|pannanum|pannanun|padikanum|eluthanum|seiyanum|sollanum|paakanum)\b",
    re.IGNORECASE,
)

_DURATION_RE = re.compile(
    r"(?:for\s+)?(\d+(?:\.\d+)?)\s*(hours?|hrs?|hr|h|minutes?|mins?|min|m|nimisham|mani)\b",
    re.IGNORECASE,
)

_ISO_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")

_HEADER_STRIP_RE = re.compile(
    r"^(?:(?:here\s+(?:is|are)\s+)?(?:my\s+|today'?s\s+|tmrw'?s\s+|tomorrow'?s\s+)?(?:brain\s*dump|tasks?|todo\s*list|to-?do|checklist|list|plan)\s*[:\-]\s*|"
    r"(?:i\s+(?:have\s+to|need\s+to|want\s+to|must|gotta)\s+)|"
    r"(?:today\s+i\s+(?:have\s+to|need\s+to|want\s+to|must)\s+)|"
    r"(?:please\s+)?(?:add|create|make|turn\s+this\s+into)\s+(?:a\s+)?(?:tasks?|checklist)\s*(?:for|to|:)?\s*)",
    re.IGNORECASE,
)

_BULLET_PREFIX_RE = re.compile(r"^\s*(?:[-*•]+|\[\s?[xX ]?\s?\]|\d+[.)])\s*")

_COURSE_ALIASES: tuple[tuple[str, str], ...] = (
    ("IT22609", r"\b(?:it22609|info\s*sec|information\s*security|crypto(?:graphy)?)\b"),
    ("IT22601", r"\b(?:it22601|machine\s*learning|\bml\b)\b"),
    ("IT22602", r"\b(?:it22602|\bnlp\b|natural\s*language)\b"),
    ("PE-II", r"\b(?:pe-?ii|professional\s*elective)\b"),
    ("OE-I", r"\b(?:oe-?i|open\s*elective)\b"),
    ("ML-LAB", r"\b(?:ml-?lab|machine\s*learning\s*lab)\b"),
    ("NLP-LAB", r"\b(?:nlp-?lab|natural\s*language\s*lab)\b"),
    ("MINI-PROJ", r"\b(?:mini-?proj|mini\s*project)\b"),
    ("ICS-NC", r"\b(?:ics-?nc|indian\s*constitution)\b"),
)

_CATEGORY_PRESETS: tuple[tuple[str, str], ...] = (
    ("placement", r"\b(?:aptitude|quant|reasoning|dsa|leetcode|coding|resume|cv|interview|mock|company|placement|sql|arrays?|trees?|graphs?|dp)\b"),
    ("DBMS", r"\bdbms\b"),
    ("OS", r"\b(?:operating\s+systems?|\bos\b|deadlock|paging|scheduling)\b"),
    ("CN", r"\b(?:computer\s+networks?|\bcn\b|tcp|routing)\b"),
    ("personal", r"\b(?:call|mom|dad|family|bank|grocer(?:y|ies)|laundry|clean|doctor|dentist|rent|bill|gym|walk|shop|buy)\b"),
    ("project", r"\b(?:project|repo|deploy|bug|frontend|backend|api|github)\b"),
)

_SPLIT_CONJUNCTION_RE = re.compile(
    r"\s+(?:"
    r"and\s+also|and\s+then|then\s+also|"
    r"also(?=\s+(?:finish|complete|solve|fix|call|revise|study|read|write|practice|practise|prepare|review|submit|email|mail|send|clean|buy|watch|code|implement|debug|test|learn|upload|update|meet|plan|draft|make|build|check|pay|pack|book|print)\b)|"
    r"adhuku\s+aprom|adhukaprom|aprom|appuram|appram|apram|pinnaadi|mattum|kooda|"
    r"மற்றும்|அப்புறம்|பிறகு"
    r")\s+",
    re.IGNORECASE,
)

_RIGHT_ACTION_RE = re.compile(
    r"^(?:to\s+)?(?:finish|complete|solve|fix|call|revise|study|read|write|practice|practise|"
    r"prepare|review|submit|email|mail|send|clean|buy|watch|code|implement|debug|test|learn|"
    r"upload|update|meet|plan|draft|make|build|check|pay|pack|book|print|work\s+on|go\s+through)\b|"
    r"\b(?:mudikanum|pannanum|pannanun|padikanum|eluthanum|seiyanum|sollanum|paakanum|படிக்கணும்|பண்ணனும்|முடிக்கணும்)\b",
    re.IGNORECASE,
)


class _LLMItem(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    course_category: str = Field(default="general", min_length=1, max_length=80)
    estimated_minutes: int = Field(default=30, ge=5, le=600)
    due_date: str | None = None
    priority: TaskPriority = "medium"


class _LLMDumpPayload(BaseModel):
    needs_clarification: bool = False
    clarification_question: str | None = None
    items: list[_LLMItem] = Field(default_factory=list)


def _normalize_title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9\u0B80-\u0BFF]+", " ", title.lower()).strip()


def _parse_due_date(clause: str, ref_date: date) -> date:
    iso = _ISO_DATE_RE.search(clause)
    if iso:
        try:
            return date.fromisoformat(iso.group(1))
        except ValueError:
            pass
    lower = clause.lower()
    if re.search(r"\b(?:tomorrow|tmrw|tommorow|nalaiku|nalaikku|நாளை)\b", lower):
        return ref_date + timedelta(days=1)
    if "next week" in lower:
        return ref_date + timedelta(days=7)
    return ref_date


def _parse_minutes(clause: str) -> int:
    m = _DURATION_RE.search(clause)
    if m:
        val = float(m.group(1))
        unit = m.group(2).lower()
        mins = round(val * 60) if (unit.startswith("h") or unit == "mani") else round(val)
        return max(5, min(600, mins))

    lower = clause.lower()
    if re.search(r"\b(?:call|phone|text|ping|email|mail|message|pay)\b", lower):
        return 15
    if re.search(r"\b(?:fix\s+resume|update\s+resume|revise|flashcards|notes|submit)\b", lower):
        return 30
    if re.search(r"\b(?:unit\s*\d+|sets?|problems?|mock|project|implement|assignment|lab)\b", lower):
        return 45
    return 30


def _guess_priority(clause: str) -> TaskPriority:
    lower = clause.lower()
    if re.search(r"\b(?:urgent|asap|right\s+now|immediately|overdue|due\s+today)\b", lower):
        return "urgent"
    if re.search(r"\b(?:important|high\s+priority|exam|test|quiz|submit|deadline|resume|interview)\b", lower):
        return "high"
    if re.search(r"\b(?:low\s+priority|maybe|optional|later|whenever)\b", lower):
        return "low"
    return "medium"


def _guess_category(clause: str, db_courses: list[sqlite3.Row]) -> str:
    lower = clause.lower()
    available = {str(r["code"]).upper() for r in db_courses}
    for row in db_courses:
        code = str(row["code"]).upper()
        name = str(row["name"]).lower()
        if code.lower() in lower:
            return code
        if len(name) >= 5 and name in lower:
            return code
    for code, pat in _COURSE_ALIASES:
        if code in available and re.search(pat, lower, re.IGNORECASE):
            return code
    for cat, pat in _CATEGORY_PRESETS:
        if re.search(pat, lower, re.IGNORECASE):
            return cat
    return "general"


def _clean_item_title(raw: str) -> str:
    text = _BULLET_PREFIX_RE.sub("", raw.strip())
    text = _HEADER_STRIP_RE.sub("", text).strip(" ,.;:-")
    text = re.sub(r"^(?:and|then|also)\s+", "", text, flags=re.IGNORECASE).strip(" ,.;:-")
    # Strip trailing Tamil helper filler ONLY when attached standalone after space at end? Keep intact so meaning stays faithful!
    text = _ISO_DATE_RE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip(" ,.;:-")
    if len(text) > 180:
        clipped = text[:177].rsplit(" ", 1)[0].strip()
        text = (clipped if len(clipped) >= 12 else text[:177]) + "..."
    if text and text[0].islower() and text[0].isascii():
        text = text[0].upper() + text[1:]
    return text


def _split_and_carefully(segment: str, *, from_list: bool) -> list[str]:
    """Split on `and` / Tamil connectors without breaking phrases like 'Theory and Practices'."""
    parts = _SPLIT_CONJUNCTION_RE.split(segment)
    expanded: list[str] = []
    for p in parts:
        # Handle plain English ` and ` / ` then `
        sub_pieces = re.split(r"\s+(?:and|then)\s+", p, flags=re.IGNORECASE)
        if len(sub_pieces) <= 1:
            expanded.append(p)
            continue

        acc = sub_pieces[0].strip()
        for nxt in sub_pieces[1:]:
            nxt_clean = nxt.strip()
            if not nxt_clean:
                continue
            should_split = (
                bool(_RIGHT_ACTION_RE.search(nxt_clean))
                or bool(_TASK_ACTION_HINT_RE.search(nxt_clean))
                or (
                    from_list
                    and len(acc.split()) <= 2
                    and len(nxt_clean.split()) <= 3
                    and not re.search(r"\b(?:theory|principles|algorithms|networks|systems)\b", acc, re.IGNORECASE)
                )
            )
            if should_split:
                if acc:
                    expanded.append(acc)
                acc = nxt_clean
            else:
                acc = f"{acc} and {nxt_clean}".strip()
        if acc:
            expanded.append(acc)
    return [x.strip(" ,.;") for x in expanded if x and x.strip(" ,.;")]


def split_brain_dump_rule_based(
    text: str,
    *,
    default_due: date,
    db_courses: list[sqlite3.Row],
) -> tuple[list[BrainDumpItemDraft], int]:
    """Deterministic fallback splitter handling commas, 'and', bullets, newlines, and Tamil/English dumps."""
    raw = text.strip()
    if not raw:
        return [], 0

    body = _HEADER_STRIP_RE.sub("", raw).strip()
    global_due = _parse_due_date(raw[:120], default_due) if _HEADER_STRIP_RE.match(raw) else default_due

    # 1. Split by newlines first
    lines = [ln.strip() for ln in re.split(r"\r?\n+", body) if ln.strip()]
    has_multi_line = len(lines) > 1 or any(bool(_BULLET_PREFIX_RE.match(ln)) for ln in lines)

    raw_clauses: list[str] = []
    for ln in lines:
        cleaned_ln = _BULLET_PREFIX_RE.sub("", ln).strip()
        if not cleaned_ln:
            continue
        # 2. Split numbered inline lists like "1. foo 2. bar"
        inline_numbered = re.split(r"(?:^|\s)\d+[.)]\s+", cleaned_ln)
        for chunk in inline_numbered:
            chunk = chunk.strip()
            if not chunk:
                continue
            # 3. Split on semicolons and commas (avoiding commas followed purely by a bare digit like "unit 1, 2")
            semi_parts = re.split(r";\s*|,\s*(?!\d+\b(?:\s*$|\s*(?:and|,)))", chunk)
            from_list = has_multi_line or len(semi_parts) > 1
            for sp in semi_parts:
                sp = sp.strip(" ,.;")
                if not sp:
                    continue
                raw_clauses.extend(_split_and_carefully(sp, from_list=from_list))

    seen: set[str] = set()
    items: list[BrainDumpItemDraft] = []
    duplicates_removed = 0

    for clause in raw_clauses:
        title = _clean_item_title(clause)
        if not title or len(title) < 2:
            continue
        if _EMPTY_OR_VAGUE_RE.match(title):
            continue
        key = _normalize_title_key(title)
        if not key:
            continue
        if key in seen:
            duplicates_removed += 1
            continue
        seen.add(key)

        item_due = _parse_due_date(clause, global_due)
        if not _ISO_DATE_RE.search(clause) and not re.search(
            r"\b(?:today|tomorrow|tmrw|tommorow|next\s+week|nalaiku|nalaikku)\b", clause, re.IGNORECASE
        ):
            item_due = global_due

        items.append(
            BrainDumpItemDraft(
                title=title,
                course_category=_guess_category(clause, db_courses),
                estimated_minutes=_parse_minutes(clause),
                due_date=item_due,
                priority=_guess_priority(clause),
            )
        )

    return items, duplicates_removed


def _is_unclear_dump(text: str) -> str | None:
    stripped = text.strip()
    if not stripped:
        return "Nothing was entered. What tasks do you want on today's list?"
    if _EMPTY_OR_VAGUE_RE.match(stripped):
        return "Which specific tasks or topics do you want to add to today's list?"
    # Strip header prefixes and check remaining content
    body = _HEADER_STRIP_RE.sub("", stripped).strip(" .,:;!?-")
    if not body or _EMPTY_OR_VAGUE_RE.match(body):
        return "What specific tasks should I split into your checklist?"
    # Pure punctuation or ultra-short meaningless fragment (< 3 alnum chars)
    alnum_count = sum(1 for ch in body if ch.isalnum())
    if alnum_count < 3:
        return "That looks too short to split into tasks. What do you want to get done today?"
    return None


def looks_like_brain_dump(text: str) -> bool:
    """Detect whether a chat message is a task brain dump rather than a Q&A/mentor prompt."""
    stripped = text.strip()
    if not stripped or len(stripped) < 4:
        return False
    # Never hijack explicit questions unless it contains a multi-line checklist
    lines = [ln.strip() for ln in stripped.splitlines() if ln.strip()]
    bullet_lines = sum(1 for ln in lines if _BULLET_PREFIX_RE.match(ln))
    if bullet_lines >= 2:
        return True

    if stripped.endswith("?") and _QUESTION_START_RE.match(stripped):
        return False

    if re.match(r"^(?:brain\s*dump|today'?s\s+list|my\s+list|checklist|to-?do)\s*[:\-]", stripped, re.IGNORECASE):
        return True

    if re.search(r"^(?:add|create|make|put)\b.*\b(?:checklist|to\s+today|today'?s\s+list)\b", stripped, re.IGNORECASE):
        return True

    # Multiple task clauses separated by commas/semicolons/newlines/'and'/Tamil connectors
    has_list_sep = bool(re.search(r"[,;\n]|\b(?:and|then|aprom|appuram|mattum)\b|மற்றும்", stripped, re.IGNORECASE))
    if not has_list_sep:
        return False

    action_hits = len(_TASK_ACTION_HINT_RE.findall(stripped))
    comma_parts = [p.strip() for p in re.split(r"[,;\n]+", stripped) if p.strip()]
    if len(comma_parts) >= 2 and action_hits >= 2:
        return True
    if len(comma_parts) >= 3 and action_hits >= 1:
        return True
    return bool(action_hits >= 2 and not _QUESTION_START_RE.match(stripped))


def _validate_llm_items_against_input(
    llm_items: list[BrainDumpItemDraft],
    fallback_items: list[BrainDumpItemDraft],
    raw_text: str,
) -> bool:
    """Reject merged, truncated, or hallucinated LLM extractions so fallback guarantees completeness."""
    if not llm_items:
        return len(fallback_items) == 0

    # Never allow LLM to silently merge or drop tasks compared to deterministic split
    if fallback_items and len(llm_items) < len(fallback_items):
        return False
    # Never allow LLM to invent extra tasks wildly beyond clauses
    if fallback_items and len(llm_items) > len(fallback_items) + 1:
        return False

    input_tokens = set(re.findall(r"[a-z0-9]{2,}", raw_text.lower()))
    has_non_ascii = any(ord(ch) > 127 for ch in raw_text)
    if input_tokens and not has_non_ascii:
        for item in llm_items:
            item_tokens = set(re.findall(r"[a-z0-9]{2,}", item.title.lower()))
            if item_tokens and not (item_tokens & input_tokens):
                return False
    return True


def _build_category_suggestions(db_courses: list[sqlite3.Row]) -> list[str]:
    codes = [str(r["code"]).upper() for r in db_courses]
    defaults = ["placement", "study", "DBMS", "OS", "project", "personal", "general"]
    seen: set[str] = set()
    out: list[str] = []
    for c in [*codes, *defaults]:
        if c not in seen:
            seen.add(c)
            out.append(c)
    return out


async def parse_brain_dump(
    conn: sqlite3.Connection,
    text: str,
    ollama_client: OllamaClient | None,
    *,
    default_due_date: date | None = None,
    timezone_name: str = "Asia/Kolkata",
) -> BrainDumpParseResponse:
    """
    Extract structured checklist items from a messy brain dump.
    Tries LLM JSON extraction -> 1-shot repair prompt -> deterministic rule-based fallback.
    """
    ref_date = default_due_date or scheduler_service.datetime.now(
        scheduler_service.get_tz(timezone_name)
    ).date()
    db_courses = conn.execute("SELECT id, code, name FROM courses ORDER BY id ASC").fetchall()
    suggestions = _build_category_suggestions(db_courses)

    clarify = _is_unclear_dump(text)
    if clarify is not None:
        return BrainDumpParseResponse(
            items=[],
            needs_clarification=True,
            clarification_question=clarify,
            source="clarify",
            duplicates_removed=0,
            category_suggestions=suggestions,
        )

    fallback_items, fallback_dups = split_brain_dump_rule_based(
        text, default_due=ref_date, db_courses=db_courses
    )
    if not fallback_items:
        return BrainDumpParseResponse(
            items=[],
            needs_clarification=True,
            clarification_question="I couldn't spot clear tasks in that note. List the 1-3 things you want to do today?",
            source="clarify",
            duplicates_removed=0,
            category_suggestions=suggestions,
        )

    # For huge dumps (e.g. >15 items), deterministic rule splitting avoids LLM token truncation & latency.
    if ollama_client is None or len(fallback_items) > 15:
        return BrainDumpParseResponse(
            items=fallback_items,
            needs_clarification=False,
            clarification_question=None,
            source="fallback",
            duplicates_removed=fallback_dups,
            category_suggestions=suggestions,
        )

    course_list_hint = ", ".join(f"{r['code']} ({r['name']})" for r in db_courses[:10]) or "None"
    schema_hint = (
        '{"needs_clarification": false, "clarification_question": null, '
        '"items": [{"title": "short task title", "course_category": "general", '
        '"estimated_minutes": 30, "due_date": "YYYY-MM-DD", "priority": "medium"}]}'
    )
    extract_messages = [
        {
            "role": "system",
            "content": (
                "You extract checklist tasks from a student's brain dump into strict JSON.\n"
                "Rules:\n"
                "1. Split every separate task into its own object. NEVER merge two tasks.\n"
                "2. NEVER invent tasks not mentioned by the student.\n"
                "3. Keep titles short and faithful to the student's words.\n"
                f"4. Default due_date to {ref_date.isoformat()} unless another date/tomorrow is stated.\n"
                f"5. Guess course_category from courses [{course_list_hint}] or use placement/study/DBMS/OS/personal/general.\n"
                "6. If the input has no clear actionable tasks, set needs_clarification=true with 1 short question.\n"
                f"Return ONLY valid JSON matching: {schema_hint}"
            ),
        },
        {"role": "user", "content": text.strip()},
    ]

    def _validate(raw_dict: dict[str, Any]) -> _LLMDumpPayload:
        return _LLMDumpPayload.model_validate(raw_dict)

    validated_payload: _LLMDumpPayload | None = None
    source_tag: str = "fallback"

    try:
        try:
            raw1 = await ollama_client.chat_once(
                extract_messages,
                format_json=True,
                temperature=0.1,
                num_predict=max(500, len(fallback_items) * 60),
            )
        except TypeError:
            raw1 = await ollama_client.chat_once(extract_messages)

        obj1 = extract_json_object(raw1)
        first_err = "malformed JSON"
        if obj1 is not None:
            try:
                validated_payload = _validate(obj1)
                source_tag = "llm"
            except (ValidationError, ValueError, TypeError) as exc:
                first_err = str(exc)

        if validated_payload is None:
            repair_messages = [
                *extract_messages,
                {"role": "assistant", "content": raw1[:1500]},
                {
                    "role": "user",
                    "content": (
                        f"That reply was invalid JSON ({first_err}). "
                        f"Return ONLY valid JSON matching {schema_hint}"
                    ),
                },
            ]
            try:
                raw2 = await ollama_client.chat_once(
                    repair_messages,
                    format_json=True,
                    temperature=0.0,
                    num_predict=max(500, len(fallback_items) * 60),
                )
            except TypeError:
                raw2 = await ollama_client.chat_once(repair_messages)

            obj2 = extract_json_object(raw2)
            if obj2 is not None:
                try:
                    validated_payload = _validate(obj2)
                    source_tag = "llm_repaired"
                except (ValidationError, ValueError, TypeError):
                    validated_payload = None
    except (AttributeError, SenseiError, OSError, TimeoutError, ValueError, RuntimeError):
        validated_payload = None

    if validated_payload is not None:
        if validated_payload.needs_clarification and not validated_payload.items:
            q = (validated_payload.clarification_question or "").strip() or "What specific tasks should I add?"
            return BrainDumpParseResponse(
                items=[],
                needs_clarification=True,
                clarification_question=q,
                source="clarify",
                duplicates_removed=0,
                category_suggestions=suggestions,
            )

        deduped_llm: list[BrainDumpItemDraft] = []
        seen_llm: set[str] = set()
        llm_dups = 0
        has_explicit_date_cue = bool(
            _ISO_DATE_RE.search(text)
            or re.search(
                r"\b(?:tomorrow|tmrw|tommorow|next\s+week|nalaiku|nalaikku|monday|tuesday|wednesday|thursday|friday|saturday|sunday|நாளை)\b",
                text,
                re.IGNORECASE,
            )
        )
        for item in validated_payload.items:
            clean_title = _clean_item_title(item.title)
            if not clean_title:
                continue
            k = _normalize_title_key(clean_title)
            if not k:
                continue
            if k in seen_llm:
                llm_dups += 1
                continue
            seen_llm.add(k)
            parsed_due = ref_date
            if has_explicit_date_cue and item.due_date:
                try:
                    candidate_due = date.fromisoformat(item.due_date[:10])
                    if candidate_due >= ref_date:
                        parsed_due = candidate_due
                except ValueError:
                    parsed_due = ref_date

            guessed_cat = _guess_category(clean_title, db_courses)
            chosen_cat = (
                guessed_cat
                if guessed_cat != "general"
                else (item.course_category.strip()[:80] or "general")
            )
            deduped_llm.append(
                BrainDumpItemDraft(
                    title=clean_title,
                    course_category=chosen_cat,
                    estimated_minutes=max(5, min(600, int(item.estimated_minutes))),
                    due_date=parsed_due,
                    priority=item.priority,
                )
            )

        if _validate_llm_items_against_input(deduped_llm, fallback_items, text):
            return BrainDumpParseResponse(
                items=deduped_llm,
                needs_clarification=False,
                clarification_question=None,
                source=source_tag,  # type: ignore[arg-type]
                duplicates_removed=llm_dups,
                category_suggestions=suggestions,
            )

    return BrainDumpParseResponse(
        items=fallback_items,
        needs_clarification=False,
        clarification_question=None,
        source="fallback",
        duplicates_removed=fallback_dups,
        category_suggestions=suggestions,
    )


def confirm_brain_dump(
    conn: sqlite3.Connection,
    payload: BrainDumpConfirmRequest,
    *,
    timezone_name: str = "Asia/Kolkata",
) -> BrainDumpConfirmResponse:
    """Persist confirmed editable checklist items as real tasks and refresh today's plan."""
    created: list[TaskRead] = []
    ref_today = scheduler_service.datetime.now(scheduler_service.get_tz(timezone_name)).date()
    for item in payload.items:
        created.append(
            tasks_service.create_task(
                conn,
                TaskCreate(
                    title=item.title.strip(),
                    course_category=item.course_category.strip() or "general",
                    due_date=item.due_date,
                    priority=item.priority,
                    estimated_minutes=item.estimated_minutes,
                    recurrence="none",
                ),
            )
        )
    if any(t.due_date == ref_today.isoformat() for t in created):
        scheduler_service.generate_daily_plan(conn, plan_date=ref_today)
    return BrainDumpConfirmResponse(created=created, count=len(created))
