"""Academic tracking, editable grading scale, CGPA/end-sem solver, ROI ranking, and backward study plans."""

from __future__ import annotations

import json
import math
import sqlite3
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from app.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.schemas.academics import (
    AssessmentCreate,
    AssessmentRead,
    AssessmentUpdate,
    BackwardStudyPlanRead,
    CGPASummary,
    CourseCreate,
    CourseEndSemTarget,
    CourseRead,
    CourseROIRank,
    CourseTopicCreate,
    CourseTopicRead,
    CourseTopicUpdate,
    CourseUpdate,
    EndSemTargetsRequest,
    EndSemTargetsResponse,
    GradingBand,
    InternalMarksEntryCreate,
    InternalMarksEntryRead,
    InternalMarksEntryUpdate,
    SemesterBreakdown,
    SemesterRecordCreate,
    SemesterRecordRead,
    SemesterRecordUpdate,
    StudyPlanDay,
    StudyPlanRequest,
    StudySessionCreate,
    StudySessionRead,
    TargetSGPAResponse,
)

DEFAULT_GRADING_SCALE: tuple[GradingBand, ...] = (
    GradingBand(min_percentage=90.0, grade_point=10.0, letter_grade="O"),
    GradingBand(min_percentage=80.0, grade_point=9.0, letter_grade="A+"),
    GradingBand(min_percentage=70.0, grade_point=8.0, letter_grade="A"),
    GradingBand(min_percentage=60.0, grade_point=7.0, letter_grade="B+"),
    GradingBand(min_percentage=50.0, grade_point=6.0, letter_grade="B"),
    GradingBand(min_percentage=40.0, grade_point=5.0, letter_grade="C"),
    GradingBand(min_percentage=0.0, grade_point=0.0, letter_grade="F"),
)

SVCE_R2022_GRADING_SCALE: tuple[GradingBand, ...] = (
    GradingBand(min_percentage=91.0, grade_point=10.0, letter_grade="O"),
    GradingBand(min_percentage=81.0, grade_point=9.0, letter_grade="A+"),
    GradingBand(min_percentage=71.0, grade_point=8.0, letter_grade="A"),
    GradingBand(min_percentage=66.0, grade_point=7.0, letter_grade="B+"),
    GradingBand(min_percentage=56.0, grade_point=6.0, letter_grade="B"),
    GradingBand(min_percentage=50.0, grade_point=5.0, letter_grade="C"),
    GradingBand(min_percentage=0.0, grade_point=0.0, letter_grade="U"),
)


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _round_half_up(value: float, digits: int = 2) -> float:
    quant = Decimal(1) if digits == 0 else Decimal(f"1.{'0' * digits}")
    return float(Decimal(str(round(value, digits + 6))).quantize(quant, rounding=ROUND_HALF_UP))


def get_grading_scale(conn: sqlite3.Connection) -> list[GradingBand]:
    """Return the configured university grading scale sorted descending by min_percentage."""
    rows = conn.execute(
        "SELECT min_percentage, grade_point, letter_grade FROM grading_scale ORDER BY min_percentage DESC"
    ).fetchall()
    if not rows:
        return list(DEFAULT_GRADING_SCALE)
    return [
        GradingBand(
            min_percentage=float(r["min_percentage"]),
            grade_point=float(r["grade_point"]),
            letter_grade=str(r["letter_grade"]),
        )
        for r in rows
    ]


def _internal_row_to_read(row: sqlite3.Row) -> InternalMarksEntryRead:
    cats = [float(row[k]) for k in ("cat1", "cat2", "cat3") if row[k] is not None]
    assigns = [float(row[k]) for k in ("assign1", "assign2", "assign3") if row[k] is not None]
    cat_avg_50 = _round_half_up(sum(cats) / len(cats), 2) if cats else None
    assign_avg_50 = _round_half_up(sum(assigns) / len(assigns), 2) if assigns else None

    fa_out_of_40: float | None = None
    if int(row["subid"]) == 1:
        cycle_scores: list[float] = []
        for cat_key, assign_key in (("cat1", "assign1"), ("cat2", "assign2"), ("cat3", "assign3")):
            c_val = row[cat_key]
            a_val = row[assign_key]
            if c_val is not None or a_val is not None:
                c_num = float(c_val) if c_val is not None else 0.0
                a_num = float(a_val) if a_val is not None else 0.0
                cycle_scores.append(0.70 * c_num + 0.30 * a_num)
        if cycle_scores:
            fa_out_of_40 = _round_half_up((sum(cycle_scores) / (50.0 * len(cycle_scores))) * 40.0, 1)

    return InternalMarksEntryRead(
        id=int(row["id"]),
        session_label=str(row["session_label"]),
        semester=int(row["semester"]),
        course_code=str(row["course_code"]),
        course_name=str(row["course_name"]),
        cat1=float(row["cat1"]) if row["cat1"] is not None else None,
        assign1=float(row["assign1"]) if row["assign1"] is not None else None,
        cat2=float(row["cat2"]) if row["cat2"] is not None else None,
        assign2=float(row["assign2"]) if row["assign2"] is not None else None,
        cat3=float(row["cat3"]) if row["cat3"] is not None else None,
        assign3=float(row["assign3"]) if row["assign3"] is not None else None,
        model_exam=float(row["model_exam"]) if row["model_exam"] is not None else None,
        subid=int(row["subid"]),
        courseno=str(row["courseno"] or ""),
        cat_avg_50=cat_avg_50,
        assign_avg_50=assign_avg_50,
        fa_out_of_40=fa_out_of_40,
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def list_internal_marks(
    conn: sqlite3.Connection,
    *,
    semester: int | None = None,
    session_label: str | None = None,
) -> list[InternalMarksEntryRead]:
    clauses: list[str] = []
    params: list[object] = []
    if semester is not None:
        clauses.append("semester = ?")
        params.append(semester)
    if session_label is not None and session_label.strip():
        clauses.append("UPPER(session_label) = ?")
        params.append(session_label.strip().upper())
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"""
        SELECT * FROM internal_marks_entries
        {where_sql}
        ORDER BY semester DESC, session_label DESC, subid ASC, CAST(NULLIF(courseno, '') AS INTEGER) ASC, id ASC
        """,
        params,
    ).fetchall()
    return [_internal_row_to_read(r) for r in rows]


def upsert_internal_marks(
    conn: sqlite3.Connection, payload: InternalMarksEntryCreate
) -> InternalMarksEntryRead:
    now = _utc_now_iso()
    session_clean = payload.session_label.strip().upper()
    code_clean = payload.course_code.strip().upper()
    name_clean = payload.course_name.strip()
    courseno_clean = payload.courseno.strip()

    existing = conn.execute(
        """
        SELECT id FROM internal_marks_entries
        WHERE semester = ? AND UPPER(course_code) = ?
        """,
        (payload.semester, code_clean),
    ).fetchone()

    if existing is None:
        cur = conn.execute(
            """
            INSERT INTO internal_marks_entries (
                session_label, semester, course_code, course_name,
                cat1, assign1, cat2, assign2, cat3, assign3, model_exam,
                subid, courseno, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_clean,
                payload.semester,
                code_clean,
                name_clean,
                payload.cat1,
                payload.assign1,
                payload.cat2,
                payload.assign2,
                payload.cat3,
                payload.assign3,
                payload.model_exam,
                payload.subid,
                courseno_clean,
                now,
                now,
            ),
        )
        row_id = int(cur.lastrowid)
    else:
        row_id = int(existing["id"])
        conn.execute(
            """
            UPDATE internal_marks_entries
            SET session_label = ?, course_name = ?, cat1 = ?, assign1 = ?, cat2 = ?, assign2 = ?,
                cat3 = ?, assign3 = ?, model_exam = ?, subid = ?, courseno = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                session_clean,
                name_clean,
                payload.cat1,
                payload.assign1,
                payload.cat2,
                payload.assign2,
                payload.cat3,
                payload.assign3,
                payload.model_exam,
                payload.subid,
                courseno_clean,
                now,
                row_id,
            ),
        )
    row = conn.execute("SELECT * FROM internal_marks_entries WHERE id = ?", (row_id,)).fetchone()
    assert row is not None
    return _internal_row_to_read(row)


def update_internal_marks(
    conn: sqlite3.Connection, entry_id: int, payload: InternalMarksEntryUpdate
) -> InternalMarksEntryRead:
    existing = conn.execute(
        "SELECT * FROM internal_marks_entries WHERE id = ?", (entry_id,)
    ).fetchone()
    if existing is None:
        raise NotFoundError(f"Internal marks entry {entry_id} not found.")

    fields = payload.model_dump(exclude_unset=True)
    if not fields:
        return _internal_row_to_read(existing)

    conn.execute(
        """
        UPDATE internal_marks_entries
        SET session_label = ?, semester = ?, course_code = ?, course_name = ?,
            cat1 = ?, assign1 = ?, cat2 = ?, assign2 = ?, cat3 = ?, assign3 = ?,
            model_exam = ?, subid = ?, courseno = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            fields["session_label"].strip().upper() if "session_label" in fields and fields["session_label"] is not None else existing["session_label"],
            fields.get("semester", existing["semester"]),
            fields["course_code"].strip().upper() if "course_code" in fields and fields["course_code"] is not None else existing["course_code"],
            fields["course_name"].strip() if "course_name" in fields and fields["course_name"] is not None else existing["course_name"],
            fields["cat1"] if "cat1" in fields else existing["cat1"],
            fields["assign1"] if "assign1" in fields else existing["assign1"],
            fields["cat2"] if "cat2" in fields else existing["cat2"],
            fields["assign2"] if "assign2" in fields else existing["assign2"],
            fields["cat3"] if "cat3" in fields else existing["cat3"],
            fields["assign3"] if "assign3" in fields else existing["assign3"],
            fields["model_exam"] if "model_exam" in fields else existing["model_exam"],
            fields.get("subid", existing["subid"]),
            fields["courseno"].strip() if "courseno" in fields and fields["courseno"] is not None else existing["courseno"],
            _utc_now_iso(),
            entry_id,
        ),
    )
    updated = conn.execute(
        "SELECT * FROM internal_marks_entries WHERE id = ?", (entry_id,)
    ).fetchone()
    assert updated is not None
    return _internal_row_to_read(updated)


def delete_internal_marks(conn: sqlite3.Connection, entry_id: int) -> None:
    cur = conn.execute("DELETE FROM internal_marks_entries WHERE id = ?", (entry_id,))
    if cur.rowcount == 0:
        raise NotFoundError(f"Internal marks entry {entry_id} not found.")


def update_grading_scale(conn: sqlite3.Connection, bands: Sequence[GradingBand]) -> list[GradingBand]:
    """Validate and replace the stored grading scale."""
    ordered = sorted(bands, key=lambda b: b.min_percentage, reverse=True)
    seen_thresholds: set[float] = set()
    for idx, band in enumerate(ordered):
        if band.min_percentage in seen_thresholds:
            raise ValidationDomainError(f"Duplicate min_percentage threshold: {band.min_percentage}")
        seen_thresholds.add(band.min_percentage)
        if idx > 0 and band.grade_point > ordered[idx - 1].grade_point:
            raise ValidationDomainError(
                "grade_point must be non-increasing as min_percentage decreases."
            )

    if ordered[-1].min_percentage > 0.0:
        raise ValidationDomainError("Grading scale must include a 0.0 min_percentage floor band.")

    conn.execute("DELETE FROM grading_scale")
    conn.executemany(
        "INSERT INTO grading_scale (min_percentage, grade_point, letter_grade) VALUES (?, ?, ?)",
        [(b.min_percentage, b.grade_point, b.letter_grade.strip()) for b in ordered],
    )
    return get_grading_scale(conn)


def percentage_to_grade_point(
    percentage: float,
    bands: Sequence[GradingBand] | None = None,
) -> float:
    """Convert an assessment percentage (0-100) to a grade point using the active grading scale."""
    if percentage < 0:
        raise ValidationDomainError("Percentage cannot be negative.")
    scale = sorted(bands if bands is not None else DEFAULT_GRADING_SCALE, key=lambda b: b.min_percentage, reverse=True)
    for band in scale:
        if percentage >= band.min_percentage:
            return float(band.grade_point)
    return 0.0


def compute_course_assessment_breakdown(
    assessments: Sequence[Mapping[str, object]],
) -> tuple[float | None, float | None, float, float]:
    """
    Compute (internal_earned_wt, assignment_earned_wt, total_earned_wt, completed_weightage)
    from graded assessments.
    """
    internal_earned = 0.0
    has_internal = False
    assignment_earned = 0.0
    has_assignment = False
    total_earned = 0.0
    completed_wt = 0.0

    for item in assessments:
        marks = item["marks_obtained"]
        max_marks = float(item["max_marks"])
        weightage = float(item["weightage"])
        if marks is None or max_marks <= 0 or weightage <= 0:
            continue
        earned = (float(marks) / max_marks) * weightage
        total_earned += earned
        completed_wt += weightage
        kind = item["kind"] if "kind" in (item.keys() if hasattr(item, "keys") else ()) else "other"
        if kind == "assignment":
            assignment_earned += earned
            has_assignment = True
        elif kind in {"midterm", "quiz", "lab", "project", "other"}:
            internal_earned += earned
            has_internal = True

    return (
        round(internal_earned, 2) if has_internal else None,
        round(assignment_earned, 2) if has_assignment else None,
        round(total_earned, 2),
        round(completed_wt, 2),
    )


def compute_course_estimated_performance(
    assessments: Sequence[Mapping[str, object]],
    bands: Sequence[GradingBand] | None = None,
) -> tuple[float | None, float | None]:
    """Compute weighted percentage and estimated grade point from graded assessments."""
    _, _, earned_weighted, total_weight = compute_course_assessment_breakdown(assessments)
    if total_weight <= 0:
        return None, None
    percentage = round((earned_weighted / total_weight) * 100.0, 2)
    return percentage, percentage_to_grade_point(percentage, bands)


def compute_weighted_sgpa(course_points: Sequence[tuple[float, float]]) -> tuple[float | None, float]:
    """Compute credit-weighted SGPA from (credits, grade_point) pairs, ignoring 0-credit courses."""
    total_credits = sum(credits for credits, _ in course_points if credits > 0)
    if total_credits <= 0:
        return None, 0.0
    total_points = sum(credits * gp for credits, gp in course_points if credits > 0)
    return round(total_points / total_credits, 4), round(total_credits, 2)


def _format_gpa(value: float) -> str:
    txt = f"{value:.3f}".rstrip("0")
    if txt.endswith("."):
        return f"{value:.2f}"
    parts = txt.split(".")
    if len(parts) == 2 and len(parts[1]) < 2:
        return f"{value:.2f}"
    return txt


def _row_get(row: Mapping[str, object], key: str, default: object = None) -> object:
    try:
        return row[key]
    except (KeyError, IndexError):
        return default


def compute_cgpa_summary(
    semester_records: Sequence[Mapping[str, object]],
    courses: Sequence[Mapping[str, object]],
    assessments_by_course: Mapping[int, Sequence[Mapping[str, object]]],
    bands: Sequence[GradingBand] | None = None,
    *,
    official_cgpa: float | None = None,
) -> CGPASummary:
    """Compute recorded and projected CGPA across semester records and courses without double-counting."""
    recorded_points = 0.0
    recorded_credits = 0.0
    projected_points = 0.0
    projected_credits = 0.0
    breakdowns: list[SemesterBreakdown] = []

    recorded_semesters: set[int] = set()
    latest_explicit_cum_cgpa: float | None = None
    for rec in sorted(semester_records, key=lambda r: int(r["semester"])):
        sem = int(rec["semester"])
        credits = float(rec["total_credits"])
        raw_earned = _row_get(rec, "earned_credits")
        earned_credits = (
            round(float(raw_earned), 2)
            if raw_earned is not None
            else (round(credits, 2) if rec["status"] == "completed" else 0.0)
        )
        sgpa = float(rec["sgpa"])
        recorded_semesters.add(sem)

        if rec["status"] == "completed":
            recorded_points += credits * sgpa
            recorded_credits += credits
        projected_points += credits * sgpa
        projected_credits += credits

        raw_cum = _row_get(rec, "cumulative_cgpa")
        if raw_cum is not None:
            cum_cgpa = round(float(raw_cum), 3)
            if rec["status"] == "completed":
                latest_explicit_cum_cgpa = cum_cgpa
        elif rec["status"] == "completed" and recorded_credits > 0:
            cum_cgpa = _round_half_up(recorded_points / recorded_credits, 3)
        else:
            cum_cgpa = None

        breakdowns.append(
            SemesterBreakdown(
                semester=sem,
                credits=round(credits, 2),
                earned_credits=earned_credits,
                sgpa=round(sgpa, 3),
                cumulative_cgpa=cum_cgpa,
                source="semester_record",
            )
        )

    courses_by_sem: dict[int, list[Mapping[str, object]]] = defaultdict(list)
    for course in courses:
        sem = int(course["semester"])
        if sem not in recorded_semesters:
            courses_by_sem[sem].append(course)

    for sem in sorted(courses_by_sem):
        explicit_pairs: list[tuple[float, float]] = []
        projected_pairs: list[tuple[float, float]] = []
        used_projected = False

        for course in courses_by_sem[sem]:
            credits = float(course["credits"])
            if credits <= 0:
                continue
            if course["grade_point"] is not None:
                gp = float(course["grade_point"])
                explicit_pairs.append((credits, gp))
                projected_pairs.append((credits, gp))
            else:
                _, est_gp = compute_course_estimated_performance(
                    assessments_by_course.get(int(course["id"]), ()),
                    bands=bands,
                )
                if est_gp is not None:
                    projected_pairs.append((credits, est_gp))
                    used_projected = True

        if explicit_pairs and len(explicit_pairs) == len(projected_pairs) and not used_projected:
            sgpa, sem_credits = compute_weighted_sgpa(explicit_pairs)
            if sgpa is not None:
                breakdowns.append(
                    SemesterBreakdown(
                        semester=sem,
                        credits=sem_credits,
                        sgpa=_round_half_up(sgpa, 2),
                        source="courses_explicit",
                    )
                )
        elif projected_pairs:
            sgpa, sem_credits = compute_weighted_sgpa(projected_pairs)
            if sgpa is not None:
                breakdowns.append(
                    SemesterBreakdown(
                        semester=sem,
                        credits=sem_credits,
                        sgpa=_round_half_up(sgpa, 2),
                        source="courses_projected" if used_projected else "courses_explicit",
                    )
                )

    # Cumulative CGPA: apply retake replacement across course codes (latest attempt supersedes failed 0.0)
    latest_by_code: dict[str, tuple[int, int]] = {}
    ordered_courses = sorted(
        (c for c in courses if int(c["semester"]) not in recorded_semesters and float(c["credits"]) > 0),
        key=lambda c: (int(c["semester"]), int(c["id"])),
    )
    for idx, course in enumerate(ordered_courses):
        raw_code = course["code"] if "code" in (course.keys() if hasattr(course, "keys") else ()) else None
        key = str(raw_code).strip().upper() if raw_code else f"__ROW_{idx}"
        latest_by_code[key] = (int(course["semester"]), int(course["id"]))

    for idx, course in enumerate(ordered_courses):
        raw_code = course["code"] if "code" in (course.keys() if hasattr(course, "keys") else ()) else None
        key = str(raw_code).strip().upper() if raw_code else f"__ROW_{idx}"
        latest_sem, latest_id = latest_by_code[key]
        is_superseded = (int(course["semester"]), int(course["id"])) != (latest_sem, latest_id)
        if is_superseded and (course["grade_point"] is None or float(course["grade_point"]) == 0.0):
            continue

        credits = float(course["credits"])
        if course["grade_point"] is not None:
            gp = float(course["grade_point"])
            if course["status"] == "completed":
                recorded_points += credits * gp
                recorded_credits += credits
            projected_points += credits * gp
            projected_credits += credits
        else:
            _, est_gp = compute_course_estimated_performance(
                assessments_by_course.get(int(course["id"]), ()),
                bands=bands,
            )
            if est_gp is not None:
                projected_points += credits * est_gp
                projected_credits += credits

    recorded_cgpa = _round_half_up(recorded_points / recorded_credits, 2) if recorded_credits > 0 else None
    recorded_cgpa_3dp = _round_half_up(recorded_points / recorded_credits, 3) if recorded_credits > 0 else None
    projected_cgpa = _round_half_up(projected_points / projected_credits, 2) if projected_credits > 0 else None
    breakdowns.sort(key=lambda item: item.semester)

    candidate_official = official_cgpa if official_cgpa is not None else latest_explicit_cum_cgpa
    resolved_official = (
        round(float(candidate_official), 3)
        if candidate_official is not None
        and recorded_cgpa_3dp is not None
        and abs(float(candidate_official) - recorded_cgpa_3dp) <= 0.05
        else None
    )

    return CGPASummary(
        recorded_cgpa=recorded_cgpa,
        recorded_cgpa_3dp=recorded_cgpa_3dp,
        official_cgpa=resolved_official,
        projected_cgpa=projected_cgpa,
        completed_credits=_round_half_up(recorded_credits, 2),
        projected_total_credits=_round_half_up(projected_credits, 2),
        semesters=breakdowns,
    )


def calculate_required_sgpa(
    *,
    current_cgpa: float,
    completed_credits: float,
    upcoming_credits: float,
    target_cgpa: float,
) -> TargetSGPAResponse:
    """Calculate the SGPA needed in the upcoming semester to hit target_cgpa."""
    if upcoming_credits <= 0:
        raise ValidationDomainError("upcoming_credits must be greater than 0.")
    if completed_credits < 0:
        raise ValidationDomainError("completed_credits cannot be negative.")
    if not (0.0 <= current_cgpa <= 10.0) or not (0.0 <= target_cgpa <= 10.0):
        raise ValidationDomainError("CGPA values must be between 0.0 and 10.0.")

    total_credits = completed_credits + upcoming_credits
    required_sgpa = ((target_cgpa * total_credits) - (current_cgpa * completed_credits)) / upcoming_credits
    max_possible = ((current_cgpa * completed_credits) + (10.0 * upcoming_credits)) / total_credits

    return TargetSGPAResponse(
        current_cgpa=round(current_cgpa, 2),
        completed_credits=round(completed_credits, 2),
        upcoming_credits=round(upcoming_credits, 2),
        target_cgpa=round(target_cgpa, 2),
        required_sgpa=round(required_sgpa, 2),
        is_feasible=0.0 <= required_sgpa <= 10.0,
        max_possible_cgpa=round(max_possible, 2),
    )


def compute_endsem_targets(
    conn: sqlite3.Connection,
    payload: EndSemTargetsRequest,
    *,
    official_cgpa: float | None = None,
) -> EndSemTargetsResponse:
    """Calculate exact end-semester marks needed per course to reach target SGPA or CGPA, showing full working."""
    bands = sorted(get_grading_scale(conn), key=lambda b: b.grade_point)  # ascending by GP
    courses = conn.execute(
        "SELECT * FROM courses WHERE semester = ? AND credits > 0 ORDER BY code ASC",
        (payload.semester,),
    ).fetchall()
    if not courses:
        raise NotFoundError(f"No credit-bearing courses found for semester {payload.semester}.")

    sem_credits = round(sum(float(c["credits"]) for c in courses), 2)
    working_steps: list[str] = []

    target_sgpa = payload.target_sgpa
    if payload.target_cgpa is not None:
        prior_summary = get_cgpa_summary_from_db(conn, official_cgpa=official_cgpa)
        # Exclude target semester from prior baseline if already present
        prior_points = 0.0
        prior_credits = 0.0
        for s in prior_summary.semesters:
            if s.semester < payload.semester and s.source != "courses_projected":
                prior_points += s.credits * s.sgpa
                prior_credits += s.credits
        if prior_credits <= 0:
            raise ValidationDomainError(
                f"Cannot compute target_cgpa for semester {payload.semester} without completed prior semester records."
            )
        weighted_prior_cgpa = prior_points / prior_credits
        if official_cgpa is not None and abs(float(official_cgpa) - weighted_prior_cgpa) <= 0.05:
            prior_cgpa = float(official_cgpa)
            prior_points = prior_cgpa * prior_credits
            cgpa_label = f"{_format_gpa(prior_cgpa)} official CGPA"
        else:
            prior_cgpa = weighted_prior_cgpa
            cgpa_label = f"{_format_gpa(prior_cgpa)} CGPA"

        total_credits_after = prior_credits + sem_credits
        needed_total_points = payload.target_cgpa * total_credits_after
        needed_sem_points = needed_total_points - prior_points
        cgpa_req_sgpa = needed_sem_points / sem_credits
        working_steps.append(
            f"CGPA math: Prior {prior_credits:.2f} credits at {cgpa_label} = {prior_points:.2f} grade points. "
            f"Target {payload.target_cgpa:.2f} across {total_credits_after:.2f} credits needs {needed_total_points:.2f} points "
            f"-> remaining {needed_sem_points:.2f} points / {sem_credits:.2f} Sem {payload.semester} credits "
            f"= required SGPA {cgpa_req_sgpa:.2f}."
        )
        target_sgpa = max(target_sgpa, cgpa_req_sgpa) if target_sgpa is not None else cgpa_req_sgpa

    assert target_sgpa is not None
    working_steps.append(
        f"Semester {payload.semester} target: SGPA >= {target_sgpa:.2f} across {sem_credits:.2f} credits "
        f"(>= {target_sgpa * sem_credits:.2f} grade points)."
    )

    course_states: list[dict[str, object]] = []
    for c in courses:
        assessments = conn.execute("SELECT * FROM assessments WHERE course_id = ?", (c["id"],)).fetchall()
        _, _, earned_wt, completed_wt = compute_course_assessment_breakdown(assessments)

        upcoming_exam = conn.execute(
            """
            SELECT max_marks, weightage FROM assessments
            WHERE course_id = ? AND status = 'upcoming' AND kind = 'exam'
            ORDER BY id ASC LIMIT 1
            """,
            (c["id"],),
        ).fetchone()
        if upcoming_exam is not None:
            endsem_wt = float(upcoming_exam["weightage"])
            endsem_max = float(upcoming_exam["max_marks"])
        elif completed_wt > 0 and completed_wt < 100.0:
            endsem_wt = round(100.0 - completed_wt, 2)
            endsem_max = payload.endsem_max_marks_default
        else:
            endsem_wt = payload.endsem_weightage_default
            endsem_max = payload.endsem_max_marks_default

        total_wt = completed_wt + endsem_wt
        max_pct = ((earned_wt + endsem_wt) / total_wt) * 100.0 if total_wt > 0 else 0.0
        achievable_bands = [b for b in bands if b.min_percentage <= max_pct + 1e-9]
        if not achievable_bands:
            achievable_bands = [bands[0]]

        # Start at lowest achievable band >= target_sgpa (or highest achievable)
        chosen_idx = len(achievable_bands) - 1
        for idx, b in enumerate(achievable_bands):
            if b.grade_point >= target_sgpa - 1e-9:
                chosen_idx = idx
                break

        course_states.append(
            {
                "course": c,
                "credits": float(c["credits"]),
                "earned_wt": earned_wt,
                "completed_wt": completed_wt,
                "endsem_wt": endsem_wt,
                "endsem_max": endsem_max,
                "total_wt": total_wt,
                "achievable_bands": achievable_bands,
                "band_idx": chosen_idx,
            }
        )

    def _current_sgpa() -> float:
        pts = sum(st["credits"] * st["achievable_bands"][st["band_idx"]].grade_point for st in course_states)
        return pts / sem_credits

    # Upgrade courses where extra end-sem percentage buys the most grade points if SGPA is still below target
    while _current_sgpa() < target_sgpa - 1e-9:
        best_upgrade: tuple[float, int] | None = None
        for idx, st in enumerate(course_states):
            b_idx = int(st["band_idx"])
            avail = st["achievable_bands"]
            if b_idx + 1 >= len(avail):
                continue
            cur_band = avail[b_idx]
            nxt_band = avail[b_idx + 1]
            delta_gp = nxt_band.grade_point - cur_band.grade_point
            delta_pct = max(nxt_band.min_percentage - cur_band.min_percentage, 1.0)
            efficiency = (float(st["credits"]) * delta_gp) / delta_pct
            if best_upgrade is None or efficiency > best_upgrade[0]:
                best_upgrade = (efficiency, idx)
        if best_upgrade is None:
            break
        course_states[best_upgrade[1]]["band_idx"] = int(course_states[best_upgrade[1]]["band_idx"]) + 1

    # Trim down any excess above target_sgpa starting from the hardest band to keep marks minimal
    while True:
        best_downgrade: tuple[float, int] | None = None
        for idx, st in enumerate(course_states):
            b_idx = int(st["band_idx"])
            if b_idx <= 0:
                continue
            avail = st["achievable_bands"]
            cur_band = avail[b_idx]
            prv_band = avail[b_idx - 1]
            new_pts = sum(
                float(s["credits"]) * (
                    prv_band.grade_point if i == idx else s["achievable_bands"][s["band_idx"]].grade_point
                )
                for i, s in enumerate(course_states)
            )
            if (new_pts / sem_credits) >= target_sgpa - 1e-9:
                savings = cur_band.min_percentage - prv_band.min_percentage
                if best_downgrade is None or savings > best_downgrade[0]:
                    best_downgrade = (savings, idx)
        if best_downgrade is None:
            break
        course_states[best_downgrade[1]]["band_idx"] = int(course_states[best_downgrade[1]]["band_idx"]) - 1

    raw_achieved_sgpa = _current_sgpa()
    achieved_sgpa = _round_half_up(raw_achieved_sgpa, 2)
    is_feasible = target_sgpa <= 10.0 and raw_achieved_sgpa >= target_sgpa - 1e-9
    if not is_feasible:
        working_steps.insert(
            0,
            f"IMPOSSIBLE TARGET: Cannot reach {target_sgpa:.2f} SGPA even with 100% in all remaining "
            f"end-sem exams (maximum achievable SGPA is {achieved_sgpa:.2f}).",
        )

    course_results: list[CourseEndSemTarget] = []
    for st in course_states:
        c = st["course"]
        band: GradingBand = st["achievable_bands"][st["band_idx"]]
        earned_wt = float(st["earned_wt"])
        completed_wt = float(st["completed_wt"])
        endsem_wt = float(st["endsem_wt"])
        endsem_max = float(st["endsem_max"])
        total_wt = float(st["total_wt"])

        required_total_wt_pts = (band.min_percentage / 100.0) * total_wt
        needed_endsem_wt_pts = max(0.0, required_total_wt_pts - earned_wt)
        needed_endsem_pct = round((needed_endsem_wt_pts / endsem_wt) * 100.0, 2) if endsem_wt > 0 else 0.0
        floor_note = ""
        if (
            payload.min_endsem_pass_percentage > 0.0
            and band.grade_point > 0.0
            and endsem_wt > 0.0
            and needed_endsem_pct < payload.min_endsem_pass_percentage
        ):
            needed_endsem_pct = round(payload.min_endsem_pass_percentage, 2)
            floor_note = f" (raised to >= {payload.min_endsem_pass_percentage:.0f}% end-sem pass floor)"
        needed_endsem_marks = round((needed_endsem_pct / 100.0) * endsem_max, 2)
        achievable = needed_endsem_marks <= endsem_max + 1e-6

        c_working = (
            f"{c['code']} ({st['credits']:.1f} cr): earned {earned_wt:.2f}/{completed_wt:.2f} wt so far. "
            f"Target {band.letter_grade} (GP {band.grade_point:.1f}, >={band.min_percentage:.1f}% of {total_wt:.1f} total wt = "
            f"{required_total_wt_pts:.2f} pts) -> need {needed_endsem_wt_pts:.2f}/{endsem_wt:.1f} end-sem wt "
            f"= {needed_endsem_pct:.2f}% = {needed_endsem_marks:.2f}/{endsem_max:.1f} marks{floor_note}."
        )
        working_steps.append(c_working)
        course_results.append(
            CourseEndSemTarget(
                course_id=c["id"],
                code=c["code"],
                name=c["name"],
                credits=float(st["credits"]),
                earned_weighted_points=round(earned_wt, 2),
                completed_weightage=round(completed_wt, 2),
                endsem_weightage=round(endsem_wt, 2),
                endsem_max_marks=round(endsem_max, 2),
                target_grade_point=band.grade_point,
                target_letter_grade=band.letter_grade,
                min_total_percentage=band.min_percentage,
                needed_endsem_marks=needed_endsem_marks,
                needed_endsem_percentage=needed_endsem_pct,
                is_achievable=achievable,
                working=c_working,
            )
        )

    return EndSemTargetsResponse(
        semester=payload.semester,
        semester_credits=sem_credits,
        target_sgpa=round(target_sgpa, 2),
        target_cgpa=round(payload.target_cgpa, 2) if payload.target_cgpa is not None else None,
        achieved_sgpa_with_plan=achieved_sgpa,
        is_feasible=is_feasible,
        courses=course_results,
        working=working_steps,
    )


def rank_courses_by_roi(conn: sqlite3.Connection, *, semester: int | None = None) -> list[CourseROIRank]:
    """Rank active courses by 'marks gained per hour of effort'."""
    if semester is not None:
        courses = conn.execute(
            "SELECT * FROM courses WHERE semester = ? AND status != 'completed' AND credits > 0",
            (semester,),
        ).fetchall()
    else:
        courses = conn.execute(
            "SELECT * FROM courses WHERE status != 'completed' AND credits > 0"
        ).fetchall()

    items: list[CourseROIRank] = []
    for c in courses:
        assessments = conn.execute("SELECT * FROM assessments WHERE course_id = ?", (c["id"],)).fetchall()
        _, _, _, completed_wt = compute_course_assessment_breakdown(assessments)
        upcoming_wt = sum(float(a["weightage"]) for a in assessments if a["status"] == "upcoming")
        remaining_marks = round(upcoming_wt if upcoming_wt > 0 else max(0.0, 100.0 - completed_wt), 2)

        if c["study_hours_estimate"] is not None:
            effort_hours = float(c["study_hours_estimate"])
            effort_source = "course_estimate"
        else:
            topics = conn.execute(
                "SELECT estimated_minutes, mastery_level FROM course_topics WHERE course_id = ?",
                (c["id"],),
            ).fetchall()
            if topics:
                rem_mins = sum(
                    float(t["estimated_minutes"]) * max(0.0, 100.0 - float(t["mastery_level"])) / 100.0
                    for t in topics
                )
                effort_hours = max(0.5, round(rem_mins / 60.0, 2))
                effort_source = "topics_sum"
            else:
                effort_hours = max(2.0, round(remaining_marks * 0.2, 2))
                effort_source = "default_heuristic"

        marks_per_hour = round(remaining_marks / effort_hours, 2)
        credit_weighted = round((remaining_marks * float(c["credits"])) / effort_hours, 2)
        reason = (
            f"{remaining_marks:g} remaining marks / {effort_hours:g}h effort "
            f"= {marks_per_hour:.2f} marks/hr (credits={float(c['credits']):g}, source={effort_source})."
        )
        items.append(
            CourseROIRank(
                rank=0,
                course_id=c["id"],
                code=c["code"],
                name=c["name"],
                credits=float(c["credits"]),
                remaining_marks_available=remaining_marks,
                estimated_effort_hours=round(effort_hours, 2),
                effort_source=effort_source,  # type: ignore[arg-type]
                marks_per_hour=marks_per_hour,
                credit_weighted_marks_per_hour=credit_weighted,
                reason=reason,
            )
        )

    items.sort(
        key=lambda x: (-x.marks_per_hour, -x.credit_weighted_marks_per_hour, -x.credits, x.code)
    )
    return [item.model_copy(update={"rank": idx}) for idx, item in enumerate(items, start=1)]


def create_course_topic(
    conn: sqlite3.Connection, course_id: int, payload: CourseTopicCreate
) -> CourseTopicRead:
    course = conn.execute("SELECT id FROM courses WHERE id = ?", (course_id,)).fetchone()
    if course is None:
        raise NotFoundError(f"Course {course_id} not found.")
    now = _utc_now_iso()
    try:
        cursor = conn.execute(
            """
            INSERT INTO course_topics (course_id, name, order_index, estimated_minutes, mastery_level, notes, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                course_id,
                payload.name.strip(),
                payload.order_index,
                payload.estimated_minutes,
                payload.mastery_level,
                payload.notes.strip(),
                now,
                now,
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise ConflictError(f"Topic '{payload.name.strip()}' already exists in course {course_id}.") from exc
    row = conn.execute("SELECT * FROM course_topics WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return CourseTopicRead(**dict(row))


def list_course_topics(conn: sqlite3.Connection, course_id: int) -> list[CourseTopicRead]:
    course = conn.execute("SELECT id FROM courses WHERE id = ?", (course_id,)).fetchone()
    if course is None:
        raise NotFoundError(f"Course {course_id} not found.")
    rows = conn.execute(
        "SELECT * FROM course_topics WHERE course_id = ? ORDER BY order_index ASC, id ASC",
        (course_id,),
    ).fetchall()
    return [CourseTopicRead(**dict(r)) for r in rows]


def update_course_topic(
    conn: sqlite3.Connection, topic_id: int, payload: CourseTopicUpdate
) -> CourseTopicRead:
    existing = conn.execute("SELECT * FROM course_topics WHERE id = ?", (topic_id,)).fetchone()
    if existing is None:
        raise NotFoundError(f"Course topic {topic_id} not found.")
    fields = payload.model_dump(exclude_unset=True)
    if not fields:
        return CourseTopicRead(**dict(existing))
    conn.execute(
        """
        UPDATE course_topics
        SET name = ?, order_index = ?, estimated_minutes = ?, mastery_level = ?, notes = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            fields["name"].strip() if "name" in fields else existing["name"],
            fields.get("order_index", existing["order_index"]),
            fields.get("estimated_minutes", existing["estimated_minutes"]),
            fields.get("mastery_level", existing["mastery_level"]),
            fields["notes"].strip() if "notes" in fields else existing["notes"],
            _utc_now_iso(),
            topic_id,
        ),
    )
    row = conn.execute("SELECT * FROM course_topics WHERE id = ?", (topic_id,)).fetchone()
    return CourseTopicRead(**dict(row))


def build_backward_study_plan(
    conn: sqlite3.Connection,
    course_id: int,
    payload: StudyPlanRequest,
) -> BackwardStudyPlanRead:
    """Build a day-by-day study plan working backwards from exam_date (topics, revision cycles, past papers)."""
    course = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
    if course is None:
        raise NotFoundError(f"Course {course_id} not found.")

    exam_date = payload.exam_date
    if exam_date is None:
        exam_row = conn.execute(
            """
            SELECT exam_date FROM assessments
            WHERE course_id = ? AND status = 'upcoming' AND exam_date IS NOT NULL
            ORDER BY CASE WHEN kind = 'exam' THEN 0 ELSE 1 END, exam_date ASC
            LIMIT 1
            """,
            (course_id,),
        ).fetchone()
        if exam_row is None:
            raise ValidationDomainError(
                f"No upcoming exam_date found for course {course['code']}. Provide exam_date explicitly."
            )
        exam_date = date.fromisoformat(str(exam_row["exam_date"])[:10])

    start_date = payload.start_date or date.today()
    if start_date > exam_date:
        raise ValidationDomainError("start_date cannot be after exam_date.")

    if payload.topics:
        now = _utc_now_iso()
        for idx, raw_name in enumerate(payload.topics):
            name = raw_name.strip()
            if not name:
                continue
            conn.execute(
                """
                INSERT INTO course_topics (course_id, name, order_index, estimated_minutes, mastery_level, notes, created_at, updated_at)
                VALUES (?, ?, ?, 45, 0, '', ?, ?)
                ON CONFLICT(course_id, name) DO UPDATE SET order_index = excluded.order_index
                """,
                (course_id, name, idx, now, now),
            )

    topics = conn.execute(
        "SELECT * FROM course_topics WHERE course_id = ? ORDER BY order_index ASC, id ASC",
        (course_id,),
    ).fetchall()
    if not topics:
        raise ValidationDomainError(
            f"Course {course['code']} has no topics recorded. Add topics or pass topics in the request."
        )

    days_until_exam = (exam_date - start_date).days
    study_window_days = max(1, days_until_exam)  # study days before exam_date (or 1 sprint day if exam is today)
    dates = (
        [start_date]
        if days_until_exam == 0
        else [start_date + timedelta(days=offset) for offset in range(study_window_days)]
    )

    total_days = len(dates)
    if total_days == 1:
        schedule = [
            StudyPlanDay(
                study_date=dates[0].isoformat(),
                days_before_exam=days_until_exam,
                phase="past_paper",
                items=[
                    f"Rapid topic sweep: {', '.join(t['name'] for t in topics)}",
                    "Revision cycle: active recall of formulas & weak areas",
                    "Past-paper practice: solve 1 timed past paper and review errors",
                ],
                recommended_minutes=min(240, sum(int(t["estimated_minutes"]) for t in topics) + 60),
            )
        ]
    elif total_days == 2:
        mid = max(1, len(topics) // 2)
        schedule = [
            StudyPlanDay(
                study_date=dates[0].isoformat(),
                days_before_exam=(exam_date - dates[0]).days,
                phase="topic_study",
                items=[f"Study topic: {t['name']}" for t in topics[:mid]]
                + [f"Study topic: {t['name']}" for t in topics[mid:]],
                recommended_minutes=sum(int(t["estimated_minutes"]) for t in topics),
            ),
            StudyPlanDay(
                study_date=dates[1].isoformat(),
                days_before_exam=(exam_date - dates[1]).days,
                phase="past_paper",
                items=[
                    "Revision cycle: full-syllabus active recall",
                    "Past-paper practice: 1 timed mock + error check",
                ],
                recommended_minutes=120,
            ),
        ]
    else:
        # Allocate backwards from exam_date - 1: past papers at end, revision cycles before them, topic study first
        paper_days = min(payload.past_papers_count, max(1, total_days // 4))
        rev_days = min(payload.revision_cycles, max(1, (total_days - paper_days) // 3))
        topic_days = max(1, total_days - paper_days - rev_days)
        if topic_days + rev_days + paper_days > total_days:
            rev_days = max(1, total_days - topic_days - paper_days)

        topic_dates = dates[:topic_days]
        rev_dates = dates[topic_days : topic_days + rev_days]
        paper_dates = dates[topic_days + rev_days :]

        schedule = []
        # Distribute topics evenly across topic_dates
        buckets: list[list[sqlite3.Row]] = [[] for _ in topic_dates]
        for idx, topic in enumerate(topics):
            buckets[idx % len(topic_dates)].append(topic)
        # Re-order sequentially by chunk rather than round-robin
        chunk_size = math.ceil(len(topics) / len(topic_dates))
        for d_idx, d_val in enumerate(topic_dates):
            chunk = topics[d_idx * chunk_size : (d_idx + 1) * chunk_size]
            if not chunk:
                continue
            schedule.append(
                StudyPlanDay(
                    study_date=d_val.isoformat(),
                    days_before_exam=(exam_date - d_val).days,
                    phase="topic_study",
                    items=[f"Study & summarize: {t['name']} (~{t['estimated_minutes']}m)" for t in chunk],
                    recommended_minutes=sum(int(t["estimated_minutes"]) for t in chunk),
                )
            )

        topic_names = [t["name"] for t in topics]
        for r_idx, d_val in enumerate(rev_dates, start=1):
            focus = (
                "Full syllabus active recall + self-quiz"
                if r_idx == 1
                else "Weak-topic drill & formula/derivation recall"
            )
            schedule.append(
                StudyPlanDay(
                    study_date=d_val.isoformat(),
                    days_before_exam=(exam_date - d_val).days,
                    phase="revision_cycle",
                    items=[f"Revision Cycle {r_idx}: {focus} ({', '.join(topic_names[:4])})"],
                    recommended_minutes=90,
                )
            )

        for p_idx, d_val in enumerate(paper_dates, start=1):
            schedule.append(
                StudyPlanDay(
                    study_date=d_val.isoformat(),
                    days_before_exam=(exam_date - d_val).days,
                    phase="past_paper",
                    items=[
                        f"Past-paper practice #{p_idx}: solve full timed paper under exam conditions",
                        "Review every wrong answer and log weak points",
                    ],
                    recommended_minutes=120,
                )
            )

    first_topic = topics[0]["name"]
    first_action = (
        f"Start '{schedule[0].items[0]}' for 10 minutes—outline core definitions for '{first_topic}' without notes."
    )
    summary_lines = [
        f"Backward Study Plan for {course['code']} {course['name']} (Exam: {exam_date.isoformat()}, {days_until_exam}d away):"
    ]
    for day in schedule:
        summary_lines.append(
            f"- {day.study_date} (D-{day.days_before_exam}, {day.phase}, {day.recommended_minutes}m): "
            + "; ".join(day.items)
        )
    summary_lines.append(f"Next 10 minutes: {first_action}")
    summary_text = "\n".join(summary_lines)

    now = _utc_now_iso()
    plan_obj = BackwardStudyPlanRead(
        course_id=course_id,
        course_code=course["code"],
        course_name=course["name"],
        exam_date=exam_date.isoformat(),
        start_date=start_date.isoformat(),
        days_until_exam=days_until_exam,
        topics_count=len(topics),
        schedule=schedule,
        first_action=first_action,
        summary_text=summary_text,
    )

    conn.execute(
        """
        INSERT INTO study_plans (course_id, exam_date, plan_json, summary_text, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(course_id) DO UPDATE SET
            exam_date = excluded.exam_date,
            plan_json = excluded.plan_json,
            summary_text = excluded.summary_text,
            updated_at = excluded.updated_at
        """,
        (course_id, exam_date.isoformat(), plan_obj.model_dump_json(), summary_text, now, now),
    )
    return plan_obj


def get_saved_study_plan(conn: sqlite3.Connection, course_id: int) -> BackwardStudyPlanRead:
    row = conn.execute("SELECT plan_json FROM study_plans WHERE course_id = ?", (course_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"No saved study plan found for course {course_id}.")
    return BackwardStudyPlanRead(**json.loads(row["plan_json"]))


def create_semester_record(conn: sqlite3.Connection, payload: SemesterRecordCreate) -> SemesterRecordRead:
    now = _utc_now_iso()
    earned = (
        payload.earned_credits
        if payload.earned_credits is not None
        else (payload.total_credits if payload.status == "completed" else 0.0)
    )
    try:
        cursor = conn.execute(
            """
            INSERT INTO semester_records (
                semester, total_credits, earned_credits, sgpa, cumulative_cgpa, status, notes, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.semester,
                payload.total_credits,
                earned,
                payload.sgpa,
                payload.cumulative_cgpa,
                payload.status,
                payload.notes.strip(),
                now,
                now,
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise ConflictError(f"Semester {payload.semester} record already exists.") from exc
    row = conn.execute("SELECT * FROM semester_records WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return SemesterRecordRead(**dict(row))


def list_semester_records(conn: sqlite3.Connection) -> list[SemesterRecordRead]:
    rows = conn.execute("SELECT * FROM semester_records ORDER BY semester ASC").fetchall()
    return [SemesterRecordRead(**dict(r)) for r in rows]


def update_semester_record(
    conn: sqlite3.Connection, semester: int, payload: SemesterRecordUpdate
) -> SemesterRecordRead:
    existing = conn.execute("SELECT * FROM semester_records WHERE semester = ?", (semester,)).fetchone()
    if existing is None:
        raise NotFoundError(f"Semester {semester} record not found.")

    fields = payload.model_dump(exclude_unset=True)
    if not fields:
        return SemesterRecordRead(**dict(existing))

    conn.execute(
        """
        UPDATE semester_records
        SET total_credits = ?, earned_credits = ?, sgpa = ?, cumulative_cgpa = ?, status = ?, notes = ?, updated_at = ?
        WHERE semester = ?
        """,
        (
            fields.get("total_credits", existing["total_credits"]),
            fields.get("earned_credits", existing["earned_credits"]),
            fields.get("sgpa", existing["sgpa"]),
            fields.get("cumulative_cgpa", existing["cumulative_cgpa"]),
            fields.get("status", existing["status"]),
            fields["notes"].strip() if "notes" in fields else existing["notes"],
            _utc_now_iso(),
            semester,
        ),
    )
    updated = conn.execute("SELECT * FROM semester_records WHERE semester = ?", (semester,)).fetchone()
    return SemesterRecordRead(**dict(updated))


def delete_semester_record(conn: sqlite3.Connection, semester: int) -> None:
    cursor = conn.execute("DELETE FROM semester_records WHERE semester = ?", (semester,))
    if cursor.rowcount == 0:
        raise NotFoundError(f"Semester {semester} record not found.")


def _course_to_read(conn: sqlite3.Connection, row: sqlite3.Row, bands: Sequence[GradingBand] | None = None) -> CourseRead:
    active_bands = bands if bands is not None else get_grading_scale(conn)
    assessments = conn.execute("SELECT * FROM assessments WHERE course_id = ?", (row["id"],)).fetchall()
    int_wt, assign_wt, _, completed_wt = compute_course_assessment_breakdown(assessments)
    est_pct, est_gp = compute_course_estimated_performance(assessments, bands=active_bands)
    keys = row.keys()
    return CourseRead(
        id=row["id"],
        code=row["code"],
        name=row["name"],
        credits=row["credits"],
        semester=row["semester"],
        grade_point=row["grade_point"],
        study_hours_estimate=row["study_hours_estimate"] if "study_hours_estimate" in keys else None,
        is_retake=bool(row["is_retake"]) if "is_retake" in keys else False,
        status=row["status"],
        internal_earned_weightage=int_wt,
        assignment_earned_weightage=assign_wt,
        completed_weightage=completed_wt,
        estimated_percentage=est_pct,
        estimated_grade_point=est_gp,
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def create_course(conn: sqlite3.Connection, payload: CourseCreate) -> CourseRead:
    now = _utc_now_iso()
    try:
        cursor = conn.execute(
            """
            INSERT INTO courses (code, name, credits, semester, grade_point, study_hours_estimate, is_retake, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.code.strip().upper(),
                payload.name.strip(),
                payload.credits,
                payload.semester,
                payload.grade_point,
                payload.study_hours_estimate,
                int(payload.is_retake),
                payload.status,
                now,
                now,
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise ConflictError(
            f"Course code '{payload.code.strip().upper()}' already exists in semester {payload.semester}."
        ) from exc
    row = conn.execute("SELECT * FROM courses WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return _course_to_read(conn, row)


def list_courses(conn: sqlite3.Connection, *, semester: int | None = None) -> list[CourseRead]:
    bands = get_grading_scale(conn)
    if semester is not None:
        rows = conn.execute("SELECT * FROM courses WHERE semester = ? ORDER BY code ASC", (semester,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM courses ORDER BY semester ASC, code ASC").fetchall()
    return [_course_to_read(conn, r, bands=bands) for r in rows]


def get_course(conn: sqlite3.Connection, course_id: int) -> CourseRead:
    row = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"Course {course_id} not found.")
    return _course_to_read(conn, row)


def update_course(conn: sqlite3.Connection, course_id: int, payload: CourseUpdate) -> CourseRead:
    existing = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
    if existing is None:
        raise NotFoundError(f"Course {course_id} not found.")
    fields = payload.model_dump(exclude_unset=True)
    if not fields:
        return _course_to_read(conn, existing)

    try:
        conn.execute(
            """
            UPDATE courses
            SET code = ?, name = ?, credits = ?, semester = ?, grade_point = ?,
                study_hours_estimate = ?, is_retake = ?, status = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                fields["code"].strip().upper() if "code" in fields else existing["code"],
                fields["name"].strip() if "name" in fields else existing["name"],
                fields.get("credits", existing["credits"]),
                fields.get("semester", existing["semester"]),
                fields["grade_point"] if "grade_point" in fields else existing["grade_point"],
                (
                    fields["study_hours_estimate"]
                    if "study_hours_estimate" in fields
                    else existing["study_hours_estimate"]
                ),
                int(fields["is_retake"]) if "is_retake" in fields else existing["is_retake"],
                fields.get("status", existing["status"]),
                _utc_now_iso(),
                course_id,
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise ConflictError("Course code conflicts with an existing course.") from exc

    updated = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
    return _course_to_read(conn, updated)


def delete_course(conn: sqlite3.Connection, course_id: int) -> None:
    cursor = conn.execute("DELETE FROM courses WHERE id = ?", (course_id,))
    if cursor.rowcount == 0:
        raise NotFoundError(f"Course {course_id} not found.")


def _assessment_to_read(row: sqlite3.Row) -> AssessmentRead:
    return AssessmentRead(
        id=row["id"],
        course_id=row["course_id"],
        course_code=row["course_code"] if "course_code" in row.keys() else None,
        course_name=row["course_name"] if "course_name" in row.keys() else None,
        title=row["title"],
        kind=row["kind"],
        exam_date=row["exam_date"],
        marks_obtained=row["marks_obtained"],
        max_marks=row["max_marks"],
        weightage=row["weightage"],
        status=row["status"],
        notes=row["notes"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def create_assessment(conn: sqlite3.Connection, payload: AssessmentCreate) -> AssessmentRead:
    course = conn.execute("SELECT id FROM courses WHERE id = ?", (payload.course_id,)).fetchone()
    if course is None:
        raise NotFoundError(f"Course {payload.course_id} not found.")

    now = _utc_now_iso()
    status_val = payload.status
    if payload.marks_obtained is not None and payload.status == "upcoming":
        status_val = "completed"

    cursor = conn.execute(
        """
        INSERT INTO assessments (
            course_id, title, kind, exam_date, marks_obtained, max_marks,
            weightage, status, notes, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            payload.course_id,
            payload.title.strip(),
            payload.kind,
            payload.exam_date.isoformat() if payload.exam_date else None,
            payload.marks_obtained,
            payload.max_marks,
            payload.weightage,
            status_val,
            payload.notes.strip(),
            now,
            now,
        ),
    )
    row = conn.execute(
        """
        SELECT a.*, c.code AS course_code, c.name AS course_name
        FROM assessments a
        JOIN courses c ON c.id = a.course_id
        WHERE a.id = ?
        """,
        (cursor.lastrowid,),
    ).fetchone()
    return _assessment_to_read(row)


def list_assessments(
    conn: sqlite3.Connection,
    *,
    course_id: int | None = None,
    status: str | None = None,
) -> list[AssessmentRead]:
    clauses: list[str] = []
    params: list[object] = []
    if course_id is not None:
        clauses.append("a.course_id = ?")
        params.append(course_id)
    if status is not None:
        clauses.append("a.status = ?")
        params.append(status)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"""
        SELECT a.*, c.code AS course_code, c.name AS course_name
        FROM assessments a
        JOIN courses c ON c.id = a.course_id
        {where_sql}
        ORDER BY CASE WHEN a.exam_date IS NULL THEN 1 ELSE 0 END, a.exam_date ASC, a.id DESC
        """,
        params,
    ).fetchall()
    return [_assessment_to_read(r) for r in rows]


def update_assessment(conn: sqlite3.Connection, assessment_id: int, payload: AssessmentUpdate) -> AssessmentRead:
    existing = conn.execute("SELECT * FROM assessments WHERE id = ?", (assessment_id,)).fetchone()
    if existing is None:
        raise NotFoundError(f"Assessment {assessment_id} not found.")

    fields = payload.model_dump(exclude_unset=True)
    if not fields:
        row = conn.execute(
            """
            SELECT a.*, c.code AS course_code, c.name AS course_name
            FROM assessments a JOIN courses c ON c.id = a.course_id
            WHERE a.id = ?
            """,
            (assessment_id,),
        ).fetchone()
        return _assessment_to_read(row)

    new_marks = fields["marks_obtained"] if "marks_obtained" in fields else existing["marks_obtained"]
    new_max = fields.get("max_marks", existing["max_marks"])
    if new_marks is not None and new_marks > new_max:
        raise ValidationDomainError("marks_obtained cannot exceed max_marks.")

    if "exam_date" in fields:
        new_exam_date = fields["exam_date"].isoformat() if fields["exam_date"] is not None else None
    else:
        new_exam_date = existing["exam_date"]

    new_status = fields.get("status", existing["status"])
    if (
        "marks_obtained" in fields
        and new_marks is not None
        and "status" not in fields
        and existing["status"] == "upcoming"
    ):
        new_status = "completed"

    conn.execute(
        """
        UPDATE assessments
        SET title = ?, kind = ?, exam_date = ?, marks_obtained = ?, max_marks = ?,
            weightage = ?, status = ?, notes = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            fields["title"].strip() if "title" in fields else existing["title"],
            fields.get("kind", existing["kind"]),
            new_exam_date,
            new_marks,
            new_max,
            fields.get("weightage", existing["weightage"]),
            new_status,
            fields["notes"].strip() if "notes" in fields else existing["notes"],
            _utc_now_iso(),
            assessment_id,
        ),
    )
    row = conn.execute(
        """
        SELECT a.*, c.code AS course_code, c.name AS course_name
        FROM assessments a JOIN courses c ON c.id = a.course_id
        WHERE a.id = ?
        """,
        (assessment_id,),
    ).fetchone()
    return _assessment_to_read(row)


def delete_assessment(conn: sqlite3.Connection, assessment_id: int) -> None:
    cursor = conn.execute("DELETE FROM assessments WHERE id = ?", (assessment_id,))
    if cursor.rowcount == 0:
        raise NotFoundError(f"Assessment {assessment_id} not found.")


def get_cgpa_summary_from_db(
    conn: sqlite3.Connection,
    *,
    official_cgpa: float | None = None,
) -> CGPASummary:
    sem_records = conn.execute("SELECT * FROM semester_records ORDER BY semester ASC").fetchall()
    courses = conn.execute("SELECT * FROM courses ORDER BY semester ASC, code ASC").fetchall()
    assessments = conn.execute("SELECT * FROM assessments").fetchall()
    bands = get_grading_scale(conn)
    by_course: dict[int, list[sqlite3.Row]] = defaultdict(list)
    for item in assessments:
        by_course[int(item["course_id"])].append(item)
    return compute_cgpa_summary(
        sem_records,
        courses,
        by_course,
        bands=bands,
        official_cgpa=official_cgpa,
    )


def create_study_session(conn: sqlite3.Connection, payload: StudySessionCreate) -> StudySessionRead:
    course_row = conn.execute("SELECT id, code, name FROM courses WHERE id = ?", (payload.course_id,)).fetchone()
    if course_row is None:
        raise NotFoundError(f"Course {payload.course_id} not found.")

    topic_name: str | None = None
    if payload.topic_id is not None:
        t_row = conn.execute(
            "SELECT id, name FROM course_topics WHERE id = ? AND course_id = ?",
            (payload.topic_id, payload.course_id),
        ).fetchone()
        if t_row is None:
            raise NotFoundError(f"Topic {payload.topic_id} not found under course {payload.course_id}.")
        topic_name = str(t_row["name"])

    now = _utc_now_iso()
    cur = conn.execute(
        """
        INSERT INTO study_sessions (course_id, topic_id, duration_minutes, mode, notes, logged_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (payload.course_id, payload.topic_id, payload.duration_minutes, payload.mode, payload.notes.strip(), now),
    )
    return StudySessionRead(
        id=int(cur.lastrowid),
        course_id=int(course_row["id"]),
        course_code=str(course_row["code"]),
        course_name=str(course_row["name"]),
        topic_id=payload.topic_id,
        topic_name=topic_name,
        duration_minutes=payload.duration_minutes,
        mode=payload.mode,
        notes=payload.notes.strip(),
        logged_at=now,
    )


def list_study_sessions(
    conn: sqlite3.Connection,
    *,
    course_id: int | None = None,
    limit: int = 50,
) -> list[StudySessionRead]:
    where_sql = "WHERE s.course_id = ?" if course_id is not None else ""
    params: list[object] = [course_id] if course_id is not None else []
    params.append(limit)
    rows = conn.execute(
        f"""
        SELECT s.*, c.code AS course_code, c.name AS course_name, t.name AS topic_name
        FROM study_sessions s
        JOIN courses c ON c.id = s.course_id
        LEFT JOIN course_topics t ON t.id = s.topic_id
        {where_sql}
        ORDER BY s.id DESC
        LIMIT ?
        """,
        params,
    ).fetchall()
    return [
        StudySessionRead(
            id=int(r["id"]),
            course_id=int(r["course_id"]),
            course_code=str(r["course_code"]),
            course_name=str(r["course_name"]),
            topic_id=r["topic_id"],
            topic_name=r["topic_name"],
            duration_minutes=int(r["duration_minutes"]),
            mode=r["mode"],
            notes=str(r["notes"]),
            logged_at=str(r["logged_at"]),
        )
        for r in rows
    ]
