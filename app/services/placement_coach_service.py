"""Placement coaching services: 15-Q diagnostic, 12-week roadmap, adaptive daily practice, 4-stage coding mentor, mock interviews, and line-by-line resume review."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import UTC, date, datetime, timedelta

from app.exceptions import NotFoundError, OllamaUnavailableError, ValidationDomainError
from app.schemas.placement import (
    DailyPracticeItem,
    DailyPracticeSetRead,
    DailyPracticeSubmitRequest,
    DiagnosticQuestion,
    DiagnosticStartResponse,
    DiagnosticSubmitRequest,
    DiagnosticSubmitResponse,
    Difficulty,
    InterviewFeedback,
    InterviewTurn,
    MentorRevealRequest,
    MentorSessionRead,
    MentorStage,
    MentorStartRequest,
    MockInterviewRespondRequest,
    MockInterviewSessionRead,
    MockInterviewStartRequest,
    PlacementRoadmapRead,
    ResumeLineFix,
    ResumeReviewRead,
    ResumeReviewRequest,
    RoadmapWeek,
    TopicDiagnosticScore,
)
from app.services.ollama_client import OllamaClient, call_json_with_repair, client_for_feature

MENTOR_STAGES: tuple[MentorStage, ...] = ("hint_1", "hint_2", "approach", "code")
CORE_CATEGORIES: tuple[str, ...] = ("aptitude", "dsa", "core_cs", "sql", "hr", "communication")
_WORD_RE = re.compile(r"[a-z0-9_+#]+")


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _extract_json_block(raw: str) -> dict[str, object] | None:
    text = raw.strip()
    if text.startswith("```"):
        lines = [ln for ln in text.splitlines() if not ln.strip().startswith("```")]
        text = "\n".join(lines).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        parsed = json.loads(text[start : end + 1])
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


# --- 15-Question Mixed Diagnostic Bank ---
DIAGNOSTIC_BANK: tuple[dict[str, object], ...] = (
    {
        "category": "aptitude",
        "prompt": "A train 150m long crosses a pole in 15 seconds. What is its speed in km/h?",
        "keywords": ["36"],
    },
    {
        "category": "aptitude",
        "prompt": "If 12 workers complete a job in 10 days, how many days will 15 workers take at the same rate?",
        "keywords": ["8"],
    },
    {
        "category": "aptitude",
        "prompt": "Two fair dice are rolled. What is the probability that the sum is 7?",
        "keywords": ["1/6", "6/36", "0.166", "16.6"],
    },
    {
        "category": "dsa",
        "prompt": "What is the worst-case time complexity of binary search on a sorted array of N elements, and why?",
        "keywords": ["log", "half", "halv"],
    },
    {
        "category": "dsa",
        "prompt": "How do you find the second largest distinct element in an array in O(N) time and O(1) space?",
        "keywords": ["two var", "second_max", "second largest", "single pass", "one pass", "track two", "largest and second"],
    },
    {
        "category": "dsa",
        "prompt": "Which data structure checks balanced parentheses in O(N) time, and what happens when a closing bracket mismatches?",
        "keywords": ["stack", "pop", "mismatch", "false", "invalid"],
    },
    {
        "category": "core_cs",
        "prompt": "What is the key difference between a process and a thread regarding memory sharing?",
        "keywords": ["address", "memory", "share", "separate", "heap"],
    },
    {
        "category": "core_cs",
        "prompt": "Name the four Coffman conditions required for a deadlock to occur.",
        "keywords": ["mutual", "hold", "preemption", "circular"],
    },
    {
        "category": "core_cs",
        "prompt": "What does TCP provide that UDP does not (give two properties)?",
        "keywords": ["reliable", "order", "ack", "retransmi", "congestion", "connection"],
    },
    {
        "category": "sql",
        "prompt": "What is the difference between WHERE and HAVING in SQL?",
        "keywords": ["group", "aggregate", "row", "before", "after"],
    },
    {
        "category": "sql",
        "prompt": "Write a SQL query to find the second highest salary from an Employees(id, salary) table.",
        "keywords": ["select", "max", "salary", "where", "limit", "offset", "dense_rank"],
    },
    {
        "category": "hr",
        "prompt": "Tell me about a mistake or bug you caused in a project and what you changed afterward.",
        "keywords": ["fix", "learn", "test", "bug", "mistake", "root", "prevent"],
    },
    {
        "category": "hr",
        "prompt": "Why do you want to join an engineering team rather than working only solo with AI tools?",
        "keywords": ["team", "review", "learn", "scale", "own", "production", "collaborat"],
    },
    {
        "category": "communication",
        "prompt": "Explain REST APIs to a non-technical teammate in 2-3 clear sentences.",
        "keywords": ["request", "response", "client", "server", "data", "http"],
    },
    {
        "category": "communication",
        "prompt": "How do you ask a senior for help when blocked without wasting their time?",
        "keywords": ["tried", "error", "reproduc", "context", "specific", "steps"],
    },
)


def _grade_diagnostic_answer(answer: str, keywords: list[str]) -> bool:
    norm = answer.strip().lower()
    if len(norm) < 1:
        return False
    if any(neg in norm for neg in ("no idea", "don't know", "do not know", "not sure", "forgot", "cannot")):
        return False
    return any(kw in norm for kw in keywords)


def start_diagnostic(conn: sqlite3.Connection) -> DiagnosticStartResponse:
    """Create and return a 15-question mixed placement diagnostic."""
    questions = [
        DiagnosticQuestion(index=idx + 1, category=item["category"], prompt=str(item["prompt"]))  # type: ignore[arg-type]
        for idx, item in enumerate(DIAGNOSTIC_BANK)
    ]
    now = _utc_now_iso()
    cursor = conn.execute(
        """
        INSERT INTO placement_diagnostics (questions_json, status, created_at)
        VALUES (?, 'pending', ?)
        """,
        (json.dumps([q.model_dump() for q in questions]), now),
    )
    return DiagnosticStartResponse(
        diagnostic_id=int(cursor.lastrowid),
        total_questions=len(questions),
        questions=questions,
        created_at=now,
    )


def _build_12_week_roadmap(topic_scores: list[TopicDiagnosticScore]) -> list[RoadmapWeek]:
    """Build a 12-week roadmap weighted heavily toward weakest diagnostic topics."""
    sorted_topics = sorted(topic_scores, key=lambda s: (s.percentage, s.category))
    weak = [s.category for s in sorted_topics if s.percentage < 60.0] or [sorted_topics[0].category]
    mid = [s.category for s in sorted_topics if 60.0 <= s.percentage < 85.0]
    strong = [s.category for s in sorted_topics if s.percentage >= 85.0]

    weeks: list[RoadmapWeek] = []
    for wk in range(1, 13):
        if wk <= 4:
            # Weeks 1-4: Heavy foundation repair on weakest areas + daily logic without AI
            focus = [weak[(wk - 1) % len(weak)], weak[wk % len(weak)] if len(weak) > 1 else "dsa"]
            focus = list(dict.fromkeys(focus))
            goals = [
                f"Repair fundamentals in {', '.join(focus)} from first principles",
                "Write all coding solutions without AI autocomplete or copy-paste",
                "Complete 25 timed aptitude questions and 5 SQL queries",
            ]
            drill = "60m core logic/DSA without AI + 20m aptitude + 20m core CS recall"
        elif wk <= 8:
            # Weeks 5-8: Medium topics, SQL joins/indexing, core CS, project code ownership
            pool = mid + weak
            focus = [pool[(wk - 5) % len(pool)], "sql" if "sql" not in pool[:1] else "core_cs"]
            focus = list(dict.fromkeys(focus))
            goals = [
                f"Solve medium-difficulty problems in {', '.join(focus)}",
                "Audit your AI-built projects line-by-line and rewrite core logic from scratch",
                "Run 1 strict mock interview per week with follow-up probing",
            ]
            drill = "45m medium DSA + 30m SQL/Core CS + 15m STAR communication drill"
        else:
            # Weeks 9-12: Full placement simulation, company OAs, HR & communication polish
            focus = list(dict.fromkeys(["dsa", "core_cs", "hr", "communication", *(strong[:1])]))[:3]
            goals = [
                "Complete 2 full timed company-style OA mocks per week",
                "Polish 2-minute project walkthroughs and strict HR behavioral answers",
                "Review resume bullets and fix weak areas from mock feedback",
            ]
            drill = "45m timed mixed OA + 30m mock interview / project defense + 15m weak-spot review"

        weeks.append(
            RoadmapWeek(
                week_number=wk,
                focus_categories=focus,
                goals=goals,
                daily_drill=drill,
            )
        )
    return weeks


async def submit_diagnostic(
    conn: sqlite3.Connection,
    diagnostic_id: int,
    payload: DiagnosticSubmitRequest,
    ollama_client: OllamaClient | None = None,
) -> DiagnosticSubmitResponse:
    """Score the 15-question diagnostic by topic, update placement_topics, and generate a 12-week roadmap."""
    row = conn.execute("SELECT * FROM placement_diagnostics WHERE id = ?", (diagnostic_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"Diagnostic {diagnostic_id} not found.")

    if payload.grades is not None and len(payload.grades) != len(DIAGNOSTIC_BANK):
        raise ValidationDomainError("grades length must equal 15.")

    correct_flags: list[bool] = []
    if payload.grades is not None:
        correct_flags = list(payload.grades)
    else:
        for idx, ans in enumerate(payload.answers):
            keywords = list(DIAGNOSTIC_BANK[idx]["keywords"])  # type: ignore[arg-type]
            correct_flags.append(_grade_diagnostic_answer(ans, keywords))

    cat_correct: dict[str, int] = {c: 0 for c in CORE_CATEGORIES}
    cat_total: dict[str, int] = {c: 0 for c in CORE_CATEGORIES}
    for idx, item in enumerate(DIAGNOSTIC_BANK):
        cat = str(item["category"])
        cat_total[cat] += 1
        if correct_flags[idx]:
            cat_correct[cat] += 1

    topic_scores: list[TopicDiagnosticScore] = []
    now = _utc_now_iso()
    for cat in CORE_CATEGORIES:
        tot = cat_total[cat]
        cor = cat_correct[cat]
        pct = round((cor / tot) * 100.0, 1) if tot > 0 else 0.0
        topic_scores.append(TopicDiagnosticScore(category=cat, correct=cor, total=tot, percentage=pct))

        # Upsert topic baseline into placement_topics
        topic_name = f"{cat.upper()} Foundation"
        status_val = "confident" if pct >= 80 else ("practicing" if pct >= 50 else "learning")
        conn.execute(
            """
            INSERT INTO placement_topics (name, category, proficiency, status, notes, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'Seeded from 15-question diagnostic', ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                proficiency = excluded.proficiency,
                status = excluded.status,
                updated_at = excluded.updated_at
            """,
            (topic_name, cat, round(pct), status_val, now, now),
        )

    overall_pct = round((sum(1 for f in correct_flags if f) / len(DIAGNOSTIC_BANK)) * 100.0, 1)
    conn.execute(
        """
        UPDATE placement_diagnostics
        SET answers_json = ?, topic_scores_json = ?, overall_percentage = ?, status = 'completed', completed_at = ?
        WHERE id = ?
        """,
        (
            json.dumps(payload.answers),
            json.dumps([s.model_dump() for s in topic_scores]),
            overall_pct,
            now,
            diagnostic_id,
        ),
    )

    weeks = _build_12_week_roadmap(topic_scores)
    weakest = sorted(topic_scores, key=lambda s: s.percentage)[:2]
    summary_text = (
        f"12-Week Placement Roadmap (Diagnostic score: {overall_pct}%; "
        f"priority repair: {', '.join(f'{w.category} {w.percentage}%' for w in weakest)})."
    )
    rm_cursor = conn.execute(
        """
        INSERT INTO placement_roadmaps (diagnostic_id, weeks_json, summary_text, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (diagnostic_id, json.dumps([w.model_dump() for w in weeks]), summary_text, now),
    )

    roadmap = PlacementRoadmapRead(
        id=int(rm_cursor.lastrowid),
        diagnostic_id=diagnostic_id,
        weeks=weeks,
        completed_weeks=[],
        summary_text=summary_text,
        created_at=now,
    )

    # Schedule wrong diagnostic answers into the 1, 3, 7, 21-day spaced repetition queue
    first_due = (date.today() + timedelta(days=1)).isoformat()
    scheduled_wps: list[dict[str, object]] = []
    for idx, is_ok in enumerate(correct_flags):
        if is_ok:
            continue
        q_item = DIAGNOSTIC_BANK[idx]
        cat = str(q_item["category"])
        prompt_q = str(q_item["prompt"])
        expected_kw = ", ".join(str(k) for k in q_item["keywords"])  # type: ignore[attr-defined]
        wp_cur = conn.execute(
            """
            INSERT INTO weak_points (
                topic_id, placement_category, source_kind, session_id, question,
                student_answer, expected_answer, gap_explanation, interval_step,
                interval_days, next_review_date, review_count, status, last_reviewed_at, created_at
            )
            VALUES (NULL, ?, 'placement_diagnostic', NULL, ?, ?, ?, ?, 0, 1, ?, 0, 'active', NULL, ?)
            """,
            (
                cat,
                prompt_q,
                payload.answers[idx].strip(),
                expected_kw,
                f"Review core {cat} concept: key terms ({expected_kw}).",
                first_due,
                now,
            ),
        )
        scheduled_wps.append(
            {
                "id": int(wp_cur.lastrowid),
                "placement_category": cat,
                "question": prompt_q,
                "interval_days": 1,
                "next_review_date": first_due,
            }
        )

    return DiagnosticSubmitResponse(
        diagnostic_id=diagnostic_id,
        overall_percentage=overall_pct,
        topic_scores=topic_scores,
        roadmap=roadmap,
        scheduled_weak_points=scheduled_wps,
    )


def _row_to_roadmap(row: sqlite3.Row) -> PlacementRoadmapRead:
    keys = row.keys()
    completed_raw = (
        row["completed_weeks_json"] if "completed_weeks_json" in keys and row["completed_weeks_json"] else "[]"
    )
    return PlacementRoadmapRead(
        id=row["id"],
        diagnostic_id=row["diagnostic_id"],
        weeks=[RoadmapWeek(**w) for w in json.loads(row["weeks_json"])],
        completed_weeks=[int(w) for w in json.loads(completed_raw)],
        summary_text=row["summary_text"],
        created_at=row["created_at"],
    )


def get_latest_roadmap(conn: sqlite3.Connection) -> PlacementRoadmapRead:
    row = conn.execute("SELECT * FROM placement_roadmaps ORDER BY id DESC LIMIT 1").fetchone()
    if row is None:
        raise NotFoundError("No placement roadmap generated yet. Complete the diagnostic first.")
    return _row_to_roadmap(row)


def toggle_roadmap_week(
    conn: sqlite3.Connection, week_number: int, completed: bool
) -> PlacementRoadmapRead:
    if week_number < 1 or week_number > 12:
        raise ValidationDomainError("week_number must be between 1 and 12.")
    row = conn.execute("SELECT * FROM placement_roadmaps ORDER BY id DESC LIMIT 1").fetchone()
    if row is None:
        raise NotFoundError("No placement roadmap generated yet. Complete the diagnostic first.")
    keys = row.keys()
    done = set(
        json.loads(
            row["completed_weeks_json"] if "completed_weeks_json" in keys and row["completed_weeks_json"] else "[]"
        )
    )
    if completed:
        done.add(week_number)
    else:
        done.discard(week_number)
    sorted_done = sorted(int(w) for w in done)
    conn.execute(
        "UPDATE placement_roadmaps SET completed_weeks_json = ? WHERE id = ?",
        (json.dumps(sorted_done), row["id"]),
    )
    updated = conn.execute("SELECT * FROM placement_roadmaps WHERE id = ?", (row["id"],)).fetchone()
    return _row_to_roadmap(updated)


# --- Adaptive Daily Practice Set (1 Aptitude + 1 Coding + 1 Core CS) ---
DAILY_PRACTICE_BANK: dict[str, dict[Difficulty, list[tuple[str, str]]]] = {
    "aptitude": {
        "easy": [
            ("Percentage Change", "A price increases by 20% and then decreases by 20%. What is the net percentage change?"),
            ("Ratio & Proportion", "Divide 840 in the ratio 3:4:5. What is the largest share?"),
        ],
        "medium": [
            ("Pipes & Cisterns", "Pipe A fills a tank in 12h and Pipe B empties it in 18h. How long to fill together?"),
            ("Permutations", "How many 3-digit even numbers can be formed from digits 1, 2, 3, 4, 5 without repetition?"),
        ],
        "hard": [
            ("Conditional Probability", "Box 1 has 3R,2B balls; Box 2 has 2R,4B balls. A random box is picked and a red ball is drawn. Probability it came from Box 1?"),
            ("Time & Distance", "Two trains start 300km apart toward each other at 40 km/h and 60 km/h. A bird flies back and forth at 80 km/h until they meet. Total distance flown by bird?"),
        ],
    },
    "dsa": {
        "easy": [
            ("Second Largest Without Built-ins", "Write a function to return the second largest distinct integer in an array in O(N) time without sorting."),
            ("First Non-Repeating Character", "Given a string, return the index of the first character that appears exactly once, or -1."),
        ],
        "medium": [
            ("Subarray Sum Equals K", "Given an integer array and k, count total subarrays whose elements sum to k in O(N) time."),
            ("Next Greater Element", "For each element in an array, find the next greater element to its right using a monotonic stack."),
        ],
        "hard": [
            ("LRU Cache", "Design and implement an LRU Cache supporting O(1) get and put using a hash map and doubly linked list."),
            ("Median of Two Sorted Arrays", "Find the median of two sorted arrays in O(log(min(m, n))) time."),
        ],
    },
    "core_cs": {
        "easy": [
            ("Stack vs Heap Memory", "Explain what lives on the stack vs heap during function calls and dynamic allocation."),
            ("Primary Key vs Foreign Key", "Explain primary keys, foreign keys, and referential integrity with a 2-table example."),
        ],
        "medium": [
            ("Virtual Memory & Paging", "Explain page tables, TLB hits/misses, and what happens on a page fault."),
            ("ACID & Isolation Levels", "Compare Read Committed vs Repeatable Read and explain dirty vs phantom reads."),
        ],
        "hard": [
            ("B+ Tree Indexing", "Explain why databases use B+ trees instead of hash tables or binary trees for range queries."),
            ("TCP Congestion Control", "Trace slow start, congestion avoidance, and fast retransmit on packet loss."),
        ],
    },
}


def adapt_difficulty_for_category(conn: sqlite3.Connection, category: str) -> tuple[Difficulty, str]:
    """Adapt difficulty ('easy'|'medium'|'hard') from the last 3 practice logs in `category`."""
    rows = conn.execute(
        """
        SELECT difficulty, solved, solved_without_ai
        FROM practice_logs
        WHERE category = ?
        ORDER BY id DESC
        LIMIT 3
        """,
        (category,),
    ).fetchall()

    if not rows:
        diag = conn.execute(
            "SELECT topic_scores_json FROM placement_diagnostics WHERE status = 'completed' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if diag and diag["topic_scores_json"]:
            for item in json.loads(diag["topic_scores_json"]):
                if item["category"] == category:
                    pct = float(item["percentage"])
                    if pct >= 80.0:
                        return "medium", f"No practice logs yet; diagnostic score {pct}% -> starting at medium."
                    return "easy", f"No practice logs yet; diagnostic score {pct}% -> starting at easy."
        return "easy", "No recent results in this category; starting at easy to build consistency."

    latest = rows[0]
    latest_diff: Difficulty = latest["difficulty"]  # type: ignore[assignment]
    levels: tuple[Difficulty, ...] = ("easy", "medium", "hard")
    idx = levels.index(latest_diff)

    recent_solved = sum(1 for r in rows if int(r["solved"]) == 1)
    recent_independent = sum(1 for r in rows if int(r["solved"]) == 1 and int(r["solved_without_ai"]) == 1)

    if int(latest["solved"]) == 0 or (recent_solved / len(rows)) < 0.5:
        next_diff = levels[max(0, idx - 1)]
        return next_diff, f"Stepped down/kept {next_diff} because recent solve rate was {recent_solved}/{len(rows)}."

    if len(rows) >= 2 and recent_independent == len(rows):
        next_diff = levels[min(2, idx + 1)]
        return next_diff, f"Adapted up/kept {next_diff} after {recent_independent}/{len(rows)} solved without AI."

    return latest_diff, f"Maintained {latest_diff} based on {recent_solved}/{len(rows)} recent solves."


def generate_daily_practice_set(
    conn: sqlite3.Connection,
    *,
    practice_date: date | None = None,
) -> DailyPracticeSetRead:
    """Generate today's 1 aptitude + 1 coding + 1 core CS set with adaptive difficulty."""
    target = (practice_date or date.today()).isoformat()
    recent_titles = {
        str(r["title"])
        for r in conn.execute("SELECT title FROM practice_logs ORDER BY id DESC LIMIT 20").fetchall()
    }

    items: list[DailyPracticeItem] = []
    for cat in ("aptitude", "dsa", "core_cs"):
        diff, reason = adapt_difficulty_for_category(conn, cat)
        pool = DAILY_PRACTICE_BANK[cat][diff]
        chosen = next((entry for entry in pool if entry[0] not in recent_titles), pool[0])
        items.append(
            DailyPracticeItem(
                category=cat,  # type: ignore[arg-type]
                difficulty=diff,
                title=chosen[0],
                prompt=chosen[1],
                difficulty_reason=reason,
            )
        )

    now = _utc_now_iso()
    conn.execute(
        """
        INSERT INTO daily_practice_sets (practice_date, items_json, results_json, status, created_at)
        VALUES (?, ?, NULL, 'pending', ?)
        ON CONFLICT(practice_date) DO UPDATE SET
            items_json = excluded.items_json,
            created_at = excluded.created_at
        """,
        (target, json.dumps([i.model_dump() for i in items]), now),
    )
    return DailyPracticeSetRead(
        practice_date=target,
        items=items,
        status="pending",
        created_at=now,
    )


def get_daily_practice_set(conn: sqlite3.Connection, practice_date: date) -> DailyPracticeSetRead:
    row = conn.execute(
        "SELECT * FROM daily_practice_sets WHERE practice_date = ?",
        (practice_date.isoformat(),),
    ).fetchone()
    if row is None:
        raise NotFoundError(f"No daily practice set generated for {practice_date.isoformat()}.")
    return DailyPracticeSetRead(
        practice_date=row["practice_date"],
        items=[DailyPracticeItem(**i) for i in json.loads(row["items_json"])],
        status=row["status"],
        created_at=row["created_at"],
    )


def submit_daily_practice_results(
    conn: sqlite3.Connection,
    practice_date: date,
    payload: DailyPracticeSubmitRequest,
) -> DailyPracticeSetRead:
    """Log results for today's set into practice_logs so tomorrow's difficulty adapts."""
    date_str = practice_date.isoformat()
    row = conn.execute("SELECT * FROM daily_practice_sets WHERE practice_date = ?", (date_str,)).fetchone()
    if row is None:
        raise NotFoundError(f"No daily practice set found for {date_str}.")

    items = [DailyPracticeItem(**i) for i in json.loads(row["items_json"])]
    by_cat = {i.category: i for i in items}
    now = _utc_now_iso()

    for res in payload.results:
        matched = by_cat.get(res.category)
        title = matched.title if matched else f"Daily {res.category}"
        diff = matched.difficulty if matched else "medium"
        conn.execute(
            """
            INSERT INTO practice_logs (
                topic_id, category, title, platform, difficulty, minutes_spent,
                solved, solved_without_ai, notes, logged_at
            )
            VALUES (NULL, ?, ?, 'daily_practice', ?, ?, ?, ?, ?, ?)
            """,
            (
                res.category,
                title,
                diff,
                res.minutes_spent,
                int(res.solved),
                int(res.solved_without_ai),
                res.notes.strip(),
                now,
            ),
        )

    conn.execute(
        "UPDATE daily_practice_sets SET results_json = ?, status = 'completed' WHERE practice_date = ?",
        (json.dumps([r.model_dump() for r in payload.results]), date_str),
    )
    return get_daily_practice_set(conn, practice_date)


# --- 4-Stage Progressive Coding Mentor ---
def _fallback_mentor_stage(
    stage: MentorStage,
    title: str,
    statement: str,
    language: str,
) -> str:
    if stage == "hint_1":
        return (
            f"Hint 1 for '{title}': Identify what repeated work a brute-force nested loop would do, "
            "and check whether tracking seen values or sorting/two-pointers avoids revisiting elements."
        )
    if stage == "hint_2":
        return (
            f"Hint 2 for '{title}': Maintain explicit state variables as you scan once through the input. "
            "Write down the invariant that must hold after processing index i, plus empty/duplicate edge cases."
        )
    if stage == "approach":
        return (
            f"Approach for '{title}': 1) Initialize your state/hash structure cleanly. "
            "2) Loop once over the input updating state and checking the target condition. "
            "3) Handle edge cases (size < 2, duplicates, negatives). "
            "Complexity: target O(N) time and O(1) or O(N) extra space depending on state needed."
        )
    return (
        f"# Reference {language} solution for: {title}\n"
        f"# Problem summary: {statement[:100]}\n"
        "def solve(items):\n"
        "    # Implement the single-pass state update described in the approach\n"
        "    if not items:\n"
        "        return None\n"
        "    best = items[0]\n"
        "    for x in items[1:]:\n"
        "        if x > best:\n"
        "            best = x\n"
        "    return best\n"
    )


def _mentor_read_from_row(row: sqlite3.Row, guidance: str) -> MentorSessionRead:
    unlocked = int(row["stage_unlocked"])
    stages = json.loads(row["stages_json"])
    current_name = MENTOR_STAGES[unlocked - 1] if unlocked > 0 else "none"
    next_name = MENTOR_STAGES[unlocked] if unlocked < len(MENTOR_STAGES) else None
    return MentorSessionRead(
        id=row["id"],
        problem_title=row["problem_title"],
        language=row["language"],
        stage_unlocked=unlocked,
        current_stage_name=current_name,
        next_stage_name=next_name,
        revealed_content=stages,
        guidance_message=guidance,
        created_at=row["created_at"],
    )


def list_mentor_sessions(conn: sqlite3.Connection, *, limit: int = 15) -> list[MentorSessionRead]:
    rows = conn.execute(
        "SELECT * FROM placement_mentor_sessions ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    out: list[MentorSessionRead] = []
    for row in rows:
        unlocked = int(row["stage_unlocked"])
        msg = (
            "All stages unlocked."
            if unlocked >= len(MENTOR_STAGES)
            else f"Next stage available: '{MENTOR_STAGES[unlocked]}'."
        )
        out.append(_mentor_read_from_row(row, msg))
    return out


def start_mentor_session(conn: sqlite3.Connection, payload: MentorStartRequest) -> MentorSessionRead:
    """Start a coding mentor session at stage 0 (never giving the solution first)."""
    now = _utc_now_iso()
    cursor = conn.execute(
        """
        INSERT INTO placement_mentor_sessions (
            problem_title, problem_statement, language, student_attempt, stage_unlocked, stages_json, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, 0, '{}', ?, ?)
        """,
        (
            payload.problem_title.strip(),
            payload.problem_statement.strip(),
            payload.language.strip(),
            payload.student_attempt.strip(),
            now,
            now,
        ),
    )
    row = conn.execute(
        "SELECT * FROM placement_mentor_sessions WHERE id = ?",
        (cursor.lastrowid,),
    ).fetchone()
    guidance = (
        "No solution revealed yet. Try tracing an example by hand first; "
        "when stuck, request 'hint_1' (then 'hint_2', 'approach', and finally 'code')."
    )
    return _mentor_read_from_row(row, guidance)


async def reveal_mentor_stage(
    conn: sqlite3.Connection,
    session_id: int,
    payload: MentorRevealRequest,
    ollama_client: OllamaClient | None = None,
) -> MentorSessionRead:
    """Reveal strictly the next stage in hint_1 -> hint_2 -> approach -> code order."""
    row = conn.execute("SELECT * FROM placement_mentor_sessions WHERE id = ?", (session_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"Coding mentor session {session_id} not found.")

    unlocked = int(row["stage_unlocked"])
    stages: dict[str, str] = json.loads(row["stages_json"])

    if payload.requested_stage is not None:
        req_idx = MENTOR_STAGES.index(payload.requested_stage)
        if req_idx < unlocked:
            return _mentor_read_from_row(row, f"Stage '{payload.requested_stage}' was already unlocked.")
        if req_idx > unlocked:
            expected_next = MENTOR_STAGES[unlocked]
            raise ValidationDomainError(
                f"Cannot reveal '{payload.requested_stage}' yet. Follow the ladder: "
                f"hint_1 -> hint_2 -> approach -> code. Request '{expected_next}' next."
            )
        target_stage = payload.requested_stage
    else:
        if unlocked >= len(MENTOR_STAGES):
            return _mentor_read_from_row(row, "All stages (including code) are already unlocked.")
        target_stage = MENTOR_STAGES[unlocked]

    stage_instructions = {
        "hint_1": "Give ONLY a subtle first nudge (pattern or question to think about). NO algorithm steps and NO code.",
        "hint_2": "Give ONLY a bigger hint (key invariant, data structure, or edge case). Still NO full algorithm and NO code.",
        "approach": "Give ONLY the step-by-step algorithm and time/space complexity in plain English. Still NO code.",
        "code": f"Give clean, idiomatic {row['language']} solution code with brief inline comments.",
    }

    content: str | None = None
    if ollama_client is not None:
        try:
            content = await ollama_client.chat_once(
                [
                    {
                        "role": "system",
                        "content": (
                            "You are a strict coding mentor. Never jump ahead of the requested hint stage. "
                            + stage_instructions[target_stage]
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"Problem: {row['problem_title']}\n{row['problem_statement']}\n"
                            f"Student attempt: {payload.student_update or row['student_attempt'] or 'None yet'}\n"
                            f"Requested stage: {target_stage}"
                        ),
                    },
                ]
            )
        except OllamaUnavailableError:
            content = None

    if not content:
        content = _fallback_mentor_stage(
            target_stage,
            str(row["problem_title"]),
            str(row["problem_statement"]),
            str(row["language"]),
        )

    stages[target_stage] = content.strip()
    new_unlocked = unlocked + 1
    now = _utc_now_iso()
    conn.execute(
        """
        UPDATE placement_mentor_sessions
        SET stage_unlocked = ?, stages_json = ?, student_attempt = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            new_unlocked,
            json.dumps(stages),
            payload.student_update.strip() or row["student_attempt"],
            now,
            session_id,
        ),
    )
    updated = conn.execute("SELECT * FROM placement_mentor_sessions WHERE id = ?", (session_id,)).fetchone()
    next_msg = (
        f"Unlocked '{target_stage}'. Try coding it yourself before asking for '{MENTOR_STAGES[new_unlocked]}'."
        if new_unlocked < len(MENTOR_STAGES)
        else "Unlocked final 'code' stage. Rewrite it from scratch once without looking."
    )
    return _mentor_read_from_row(updated, next_msg)


# --- Mock Interviews (Strict Interviewer + Follow-ups + Correctness/Clarity/Confidence Feedback) ---
INTERVIEW_OPENERS: dict[str, str] = {
    "dsa": "Given an unsorted integer array, find two indices whose values sum to target. State your approach, time complexity, and edge cases.",
    "core_cs": "Walk through what happens in the OS and CPU when a process makes a blocking I/O system call.",
    "sql": "Given Orders(id, user_id, amount, created_at), find the top 2 customers by total spend in the last 30 days. Explain any index you would add.",
    "hr": "Tell me about a technical conflict or tough deadline in a project. What exact action did you take and what changed?",
    "communication": "Explain how HTTPS protects data between a browser and your backend in under 4 sentences without jargon.",
    "mixed": "Walk me through a project you built: what core logic did YOU write without AI, and what breaks first under 10x load?",
}


def _interview_from_row(row: sqlite3.Row) -> MockInterviewSessionRead:
    turns = [InterviewTurn(**t) for t in json.loads(row["turns_json"])]
    feedback = InterviewFeedback(**json.loads(row["feedback_json"])) if row["feedback_json"] else None
    return MockInterviewSessionRead(
        id=row["id"],
        interview_type=row["interview_type"],  # type: ignore[arg-type]
        target_role=row["target_role"],
        company_name=row["company_name"],
        status=row["status"],  # type: ignore[arg-type]
        questions_asked=len(turns) + (1 if row["status"] == "in_progress" else 0),
        max_questions=int(row["max_questions"]),
        current_question=row["current_question"] if row["status"] == "in_progress" else None,
        turns=turns,
        feedback=feedback,
        created_at=row["created_at"],
        completed_at=row["completed_at"],
    )


def list_mock_interviews(conn: sqlite3.Connection, *, limit: int = 20) -> list[MockInterviewSessionRead]:
    rows = conn.execute(
        "SELECT * FROM mock_interview_sessions ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [_interview_from_row(r) for r in rows]


async def start_mock_interview(
    conn: sqlite3.Connection,
    payload: MockInterviewStartRequest,
    ollama_client: OllamaClient | None = None,
) -> MockInterviewSessionRead:
    """Start a strict mock interview session."""
    question: str | None = None
    if ollama_client is not None:
        try:
            question = await ollama_client.chat_once(
                [
                    {
                        "role": "system",
                        "content": (
                            "You are a strict, fair technical interviewer. Ask ONE focused opening question "
                            f"for a {payload.interview_type} interview ({payload.target_role}). No small talk."
                        ),
                    },
                    {"role": "user", "content": f"Company context: {payload.company_name or 'Standard product engineering'}"},
                ]
            )
        except OllamaUnavailableError:
            question = None

    if not question:
        question = INTERVIEW_OPENERS.get(payload.interview_type, INTERVIEW_OPENERS["mixed"])

    now = _utc_now_iso()
    cursor = conn.execute(
        """
        INSERT INTO mock_interview_sessions (
            interview_type, target_role, company_name, turns_json, max_questions, current_question, status, created_at
        )
        VALUES (?, ?, ?, '[]', ?, ?, 'in_progress', ?)
        """,
        (
            payload.interview_type,
            payload.target_role.strip(),
            payload.company_name.strip(),
            payload.max_questions,
            question.strip(),
            now,
        ),
    )
    row = conn.execute(
        "SELECT * FROM mock_interview_sessions WHERE id = ?",
        (cursor.lastrowid,),
    ).fetchone()
    return _interview_from_row(row)


def _fallback_followup_question(last_answer: str, turn_number: int, interview_type: str) -> str:
    lower = last_answer.lower()
    if interview_type in {"dsa", "sql", "mixed"} and "o(" not in lower and "complex" not in lower and "index" not in lower:
        return "You skipped complexity/performance. What is the exact time and space complexity, and what happens on empty or duplicate inputs?"
    if turn_number == 1:
        return "Be more specific: what exact edge case or failure mode would break your answer first, and how do you handle it?"
    return "Final follow-up: defend why your approach is better than the obvious alternative under production constraints."


def _fallback_interview_feedback(turns: list[InterviewTurn]) -> InterviewFeedback:
    answers = [t.answer.strip() for t in turns]
    avg_words = sum(len(a.split()) for a in answers) / max(1, len(answers))
    hedges = sum(
        a.lower().count(phrase)
        for a in answers
        for phrase in ("maybe", "i think", "not sure", "guess", "probably", "no idea")
    )
    has_technical_markers = sum(
        1
        for a in answers
        if any(k in a.lower() for k in ("o(", "time", "space", "index", "lock", "memory", "because", "edge"))
    )

    correctness = min(10, max(2, 4 + has_technical_markers * 2))
    clarity = min(10, max(2, 4 + (3 if avg_words >= 15 else 1) + (2 if len(turns) >= 2 else 0)))
    confidence = min(10, max(2, 8 - hedges * 2 - (2 if avg_words < 8 else 0)))

    return InterviewFeedback(
        correctness_score=correctness,
        correctness_feedback=(
            "Solid technical grounding in your core points."
            if correctness >= 7
            else "Missing concrete complexity, edge cases, or technical specifics in your answers."
        ),
        clarity_score=clarity,
        clarity_feedback=(
            "Answers were structured and reasonably concise."
            if clarity >= 7
            else "Answers were too brief or lacked step-by-step structure (state assumption -> mechanism -> example)."
        ),
        confidence_score=confidence,
        confidence_feedback=(
            "Decisive phrasing with minimal hedging."
            if confidence >= 7
            else "Frequent hedging or uncertainty markers lowered confidence; state what you know directly before qualifying."
        ),
        overall_verdict=(
            f"Average score {round((correctness + clarity + confidence) / 3.0, 1)}/10. "
            "Focus next round on stating complexity and edge cases upfront without hedging."
        ),
    )


async def respond_mock_interview(
    conn: sqlite3.Connection,
    session_id: int,
    payload: MockInterviewRespondRequest,
    ollama_client: OllamaClient | None = None,
) -> MockInterviewSessionRead:
    """Record an answer and either probe with a follow-up or deliver final written feedback."""
    row = conn.execute("SELECT * FROM mock_interview_sessions WHERE id = ?", (session_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"Mock interview session {session_id} not found.")
    if row["status"] == "completed":
        raise ValidationDomainError("Mock interview session is already completed.")

    turns = [InterviewTurn(**t) for t in json.loads(row["turns_json"])]
    turns.append(
        InterviewTurn(
            question_number=len(turns) + 1,
            question=str(row["current_question"]),
            answer=payload.answer.strip(),
        )
    )
    max_q = int(row["max_questions"])
    now = _utc_now_iso()

    if not payload.finish_now and len(turns) < max_q:
        followup: str | None = None
        if ollama_client is not None:
            try:
                transcript = "\n".join(f"Q{t.question_number}: {t.question}\nA: {t.answer}" for t in turns)
                followup = await ollama_client.chat_once(
                    [
                        {
                            "role": "system",
                            "content": (
                                "You are a strict technical/HR interviewer. Probe the weakest or most vague part "
                                "of the candidate's last answer with ONE sharp follow-up question."
                            ),
                        },
                        {"role": "user", "content": transcript},
                    ]
                )
            except OllamaUnavailableError:
                followup = None
        if not followup:
            followup = _fallback_followup_question(
                payload.answer,
                len(turns),
                str(row["interview_type"]),
            )

        conn.execute(
            """
            UPDATE mock_interview_sessions
            SET turns_json = ?, current_question = ?
            WHERE id = ?
            """,
            (json.dumps([t.model_dump() for t in turns]), followup.strip(), session_id),
        )
        updated = conn.execute("SELECT * FROM mock_interview_sessions WHERE id = ?", (session_id,)).fetchone()
        return _interview_from_row(updated)

    # Complete interview & evaluate correctness, clarity, confidence
    feedback: InterviewFeedback | None = None
    if ollama_client is not None:
        try:
            transcript = "\n".join(f"Q{t.question_number}: {t.question}\nA: {t.answer}" for t in turns)
            interview_client = client_for_feature(ollama_client, "interview")
            if hasattr(interview_client, "resolve_available_model"):
                resolved = await interview_client.resolve_available_model(interview_client.model)
                interview_client = interview_client.for_feature("interview", resolved_model=resolved)
            feedback = await call_json_with_repair(
                interview_client,
                [
                    {
                        "role": "system",
                        "content": (
                            "Evaluate this mock interview strictly but fairly. Return strict JSON with keys: "
                            "correctness_score (0-10), correctness_feedback, clarity_score (0-10), "
                            "clarity_feedback, confidence_score (0-10), confidence_feedback, overall_verdict."
                        ),
                    },
                    {"role": "user", "content": transcript},
                ],
                lambda parsed: InterviewFeedback(**parsed),  # type: ignore[arg-type]
                '{"correctness_score": 0, "correctness_feedback": "str", "clarity_score": 0, "clarity_feedback": "str", "confidence_score": 0, "confidence_feedback": "str", "overall_verdict": "str"}',
            )
        except (OllamaUnavailableError, ValueError, TypeError):
            feedback = None

    if feedback is None:
        feedback = _fallback_interview_feedback(turns)

    conn.execute(
        """
        UPDATE mock_interview_sessions
        SET turns_json = ?, feedback_json = ?, status = 'completed', completed_at = ?
        WHERE id = ?
        """,
        (json.dumps([t.model_dump() for t in turns]), feedback.model_dump_json(), now, session_id),
    )

    # Also log into mock_results for unified history
    avg_score = round((feedback.correctness_score + feedback.clarity_score + feedback.confidence_score) / 3.0, 2)
    conn.execute(
        """
        INSERT INTO mock_results (title, company_or_type, mock_date, score, max_score, weak_areas, notes, created_at)
        VALUES (?, ?, ?, ?, 10.0, ?, ?, ?)
        """,
        (
            f"Mock Interview ({row['interview_type']})",
            row["company_name"] or row["target_role"],
            date.today().isoformat(),
            avg_score,
            feedback.correctness_feedback[:200],
            feedback.overall_verdict[:300],
            now,
        ),
    )

    updated = conn.execute("SELECT * FROM mock_interview_sessions WHERE id = ?", (session_id,)).fetchone()
    return _interview_from_row(updated)


# --- Line-by-Line Resume Review ---
_WEAK_PHRASES: tuple[str, ...] = (
    "worked on",
    "helped with",
    "responsible for",
    "assisted in",
    "participated in",
    "various tasks",
    "familiar with",
)


def _deterministic_resume_fixes(lines: list[tuple[int, str]], target_role: str) -> list[ResumeLineFix]:
    fixes: list[ResumeLineFix] = []
    for line_no, text in lines:
        stripped = text.strip()
        lower = stripped.lower()
        # Skip short section headers (e.g. "PROJECTS", "EDUCATION")
        if len(stripped.split()) <= 2 and stripped.isupper():
            continue

        matched_weak = next((p for p in _WEAK_PHRASES if p in lower), None)
        is_bullet = stripped.startswith(("-", "*", "•")) or len(stripped.split()) >= 6
        has_number = bool(re.search(r"\d", stripped))

        if matched_weak:
            fixes.append(
                ResumeLineFix(
                    line_number=line_no,
                    original_line=stripped,
                    issue=f"Weak passive phrasing ('{matched_weak}') hides your ownership.",
                    suggested_fix=(
                        f"Replace '{matched_weak}' with a concrete action verb (Built, Implemented, Optimized) "
                        f"plus the exact tech stack and measurable result for {target_role}."
                    ),
                    priority="high",
                )
            )
        elif is_bullet and not has_number and any(
            w in lower for w in ("built", "developed", "created", "project", "app", "api", "model")
        ):
            fixes.append(
                ResumeLineFix(
                    line_number=line_no,
                    original_line=stripped,
                    issue="Project/experience bullet lacks quantified impact, scale, or latency/accuracy metrics.",
                    suggested_fix=(
                        f"{stripped.rstrip('.')} — add concrete scope/metric (e.g., dataset size, latency, test coverage, or user count)."
                    ),
                    priority="medium",
                )
            )
        elif "ai" in lower and not any(
            w in lower for w in ("python", "fastapi", "pytorch", "sklearn", "sql", "test", "api", "evaluated")
        ):
            fixes.append(
                ResumeLineFix(
                    line_number=line_no,
                    original_line=stripped,
                    issue="Mentions AI without naming the exact engineering work, tools, or verification you owned.",
                    suggested_fix=(
                        "Specify the exact component you implemented, how you evaluated correctness, and any edge cases handled."
                    ),
                    priority="high",
                )
            )
    return fixes


async def review_resume(
    conn: sqlite3.Connection,
    payload: ResumeReviewRequest,
    ollama_client: OllamaClient | None = None,
) -> ResumeReviewRead:
    """Review a resume line-by-line and return concrete per-line fixes."""
    raw_lines = payload.resume_text.splitlines()
    numbered_lines = [(idx + 1, ln.strip()) for idx, ln in enumerate(raw_lines) if ln.strip()]
    if not numbered_lines:
        raise ValidationDomainError("resume_text contains no non-empty lines.")

    fixes: list[ResumeLineFix] = []
    source = "local"

    if ollama_client is not None:
        try:
            numbered_text = "\n".join(f"{n}: {txt}" for n, txt in numbered_lines)

            def _validate_resume(parsed: dict[str, object]) -> tuple[list[ResumeLineFix], str]:
                raw_fixes = parsed.get("fixes")
                if not isinstance(raw_fixes, list) or not raw_fixes:
                    raise ValueError("fixes must be a non-empty list")
                parsed_fixes = [ResumeLineFix(**item) for item in raw_fixes]
                summ = str(parsed.get("summary") or f"Reviewed {len(numbered_lines)} lines.")
                return parsed_fixes, summ

            resume_client = client_for_feature(ollama_client, "resume")
            if hasattr(resume_client, "resolve_available_model"):
                resolved = await resume_client.resolve_available_model(resume_client.model)
                resume_client = resume_client.for_feature("resume", resolved_model=resolved)
            res = await call_json_with_repair(
                resume_client,
                [
                    {
                        "role": "system",
                        "content": (
                            "You are a blunt senior engineering resume reviewer. Review each numbered line and return strict JSON: "
                            '{"fixes": [{"line_number": int, "original_line": str, "issue": str, "suggested_fix": str, '
                            '"priority": "high"|"medium"|"low"}], "summary": str}'
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"Target role: {payload.target_role}\n\nResume lines:\n{numbered_text}",
                    },
                ],
                _validate_resume,
                '{"fixes": [{"line_number": 1, "original_line": "str", "issue": "str", "suggested_fix": "str", "priority": "high"}], "summary": "str"}',
            )
            if res is not None:
                fixes, summary = res
                source = "ollama"
        except (OllamaUnavailableError, ValueError, TypeError):
            fixes = []

    if not fixes:
        fixes = _deterministic_resume_fixes(numbered_lines, payload.target_role)
        source = "local"
        summary = (
            f"Checked {len(numbered_lines)} non-empty lines for {payload.target_role}; "
            f"found {len(fixes)} specific line-level fix(es)."
        )

    now = _utc_now_iso()
    cursor = conn.execute(
        """
        INSERT INTO resume_reviews (target_role, resume_text, fixes_json, summary, source, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            payload.target_role.strip(),
            payload.resume_text.strip(),
            json.dumps([f.model_dump() for f in fixes]),
            summary,
            source,
            now,
        ),
    )
    return ResumeReviewRead(
        id=int(cursor.lastrowid),
        target_role=payload.target_role.strip(),
        total_lines_checked=len(numbered_lines),
        fixes=fixes,
        summary=summary,
        source=source,
        created_at=now,
    )


def list_resume_reviews(conn: sqlite3.Connection, *, limit: int = 10) -> list[ResumeReviewRead]:
    rows = conn.execute("SELECT * FROM resume_reviews ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    results: list[ResumeReviewRead] = []
    for r in rows:
        lines_count = len([ln for ln in str(r["resume_text"]).splitlines() if ln.strip()])
        results.append(
            ResumeReviewRead(
                id=r["id"],
                target_role=r["target_role"],
                total_lines_checked=lines_count,
                fixes=[ResumeLineFix(**f) for f in json.loads(r["fixes_json"])],
                summary=r["summary"],
                source=r["source"],
                created_at=r["created_at"],
            )
        )
    return results
