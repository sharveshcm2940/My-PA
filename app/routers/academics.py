"""Academics router: courses, assessments, grading scale, CGPA, ROI ranking, study plans, and teaching mode."""

from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, Query, Response, status

from app.config import Settings, get_settings
from app.db import get_db
from app.exceptions import ValidationDomainError
from app.routers.auth import get_optional_current_user
from app.schemas.academics import (
    AssessmentCreate,
    AssessmentRead,
    AssessmentStatus,
    AssessmentUpdate,
    BackwardStudyPlanRead,
    CGPASummary,
    CourseCreate,
    CourseRead,
    CourseROIRank,
    CourseTopicCreate,
    CourseTopicRead,
    CourseTopicUpdate,
    CourseUpdate,
    EndSemTargetsRequest,
    EndSemTargetsResponse,
    GradingBand,
    GradingScaleUpdate,
    InternalMarksEntryCreate,
    InternalMarksEntryRead,
    InternalMarksEntryUpdate,
    SemesterRecordCreate,
    SemesterRecordRead,
    SemesterRecordUpdate,
    StudyPlanRequest,
    StudySessionCreate,
    StudySessionRead,
    TargetSGPARequest,
    TargetSGPAResponse,
    TeachingSessionRead,
    TeachStartRequest,
    TeachSubmitRequest,
    TeachSubmitResponse,
    WeakPointRead,
    WeakPointReviewRequest,
)
from app.services import academics_service, teaching_service
from app.services.ollama_client import OllamaClient

router = APIRouter(prefix="/academics", tags=["academics"])


def _get_ollama_client(settings: Settings = Depends(get_settings)) -> OllamaClient:
    return OllamaClient.from_settings(settings)


@router.get("/grading-scale", response_model=list[GradingBand])
def get_grading_scale(db: sqlite3.Connection = Depends(get_db)) -> list[GradingBand]:
    return academics_service.get_grading_scale(db)


@router.put("/grading-scale", response_model=list[GradingBand])
def update_grading_scale(
    payload: GradingScaleUpdate, db: sqlite3.Connection = Depends(get_db)
) -> list[GradingBand]:
    return academics_service.update_grading_scale(db, payload.bands)


@router.post("/semesters", response_model=SemesterRecordRead, status_code=status.HTTP_201_CREATED)
def create_semester_record(
    payload: SemesterRecordCreate, db: sqlite3.Connection = Depends(get_db)
) -> SemesterRecordRead:
    return academics_service.create_semester_record(db, payload)


@router.get("/semesters", response_model=list[SemesterRecordRead])
def list_semester_records(db: sqlite3.Connection = Depends(get_db)) -> list[SemesterRecordRead]:
    return academics_service.list_semester_records(db)


@router.patch("/semesters/{semester}", response_model=SemesterRecordRead)
def update_semester_record(
    semester: int, payload: SemesterRecordUpdate, db: sqlite3.Connection = Depends(get_db)
) -> SemesterRecordRead:
    return academics_service.update_semester_record(db, semester, payload)


@router.delete("/semesters/{semester}", status_code=status.HTTP_204_NO_CONTENT)
def delete_semester_record(semester: int, db: sqlite3.Connection = Depends(get_db)) -> Response:
    academics_service.delete_semester_record(db, semester)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/courses", response_model=CourseRead, status_code=status.HTTP_201_CREATED)
def create_course(payload: CourseCreate, db: sqlite3.Connection = Depends(get_db)) -> CourseRead:
    return academics_service.create_course(db, payload)


@router.get("/courses", response_model=list[CourseRead])
def list_courses(
    semester: int | None = Query(default=None, ge=1, le=16),
    db: sqlite3.Connection = Depends(get_db),
) -> list[CourseRead]:
    return academics_service.list_courses(db, semester=semester)


@router.get("/courses/roi", response_model=list[CourseROIRank])
def get_courses_roi_ranking(
    semester: int | None = Query(default=None, ge=1, le=16),
    db: sqlite3.Connection = Depends(get_db),
) -> list[CourseROIRank]:
    return academics_service.rank_courses_by_roi(db, semester=semester)


@router.get("/courses/{course_id}", response_model=CourseRead)
def get_course(course_id: int, db: sqlite3.Connection = Depends(get_db)) -> CourseRead:
    return academics_service.get_course(db, course_id)


@router.patch("/courses/{course_id}", response_model=CourseRead)
def update_course(
    course_id: int, payload: CourseUpdate, db: sqlite3.Connection = Depends(get_db)
) -> CourseRead:
    return academics_service.update_course(db, course_id, payload)


@router.delete("/courses/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course(course_id: int, db: sqlite3.Connection = Depends(get_db)) -> Response:
    academics_service.delete_course(db, course_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/courses/{course_id}/topics", response_model=CourseTopicRead, status_code=status.HTTP_201_CREATED)
def create_course_topic(
    course_id: int, payload: CourseTopicCreate, db: sqlite3.Connection = Depends(get_db)
) -> CourseTopicRead:
    return academics_service.create_course_topic(db, course_id, payload)


@router.get("/courses/{course_id}/topics", response_model=list[CourseTopicRead])
def list_course_topics(course_id: int, db: sqlite3.Connection = Depends(get_db)) -> list[CourseTopicRead]:
    return academics_service.list_course_topics(db, course_id)


@router.patch("/topics/{topic_id}", response_model=CourseTopicRead)
def update_course_topic(
    topic_id: int, payload: CourseTopicUpdate, db: sqlite3.Connection = Depends(get_db)
) -> CourseTopicRead:
    return academics_service.update_course_topic(db, topic_id, payload)


@router.post("/courses/{course_id}/study-plan", response_model=BackwardStudyPlanRead)
def generate_course_study_plan(
    course_id: int, payload: StudyPlanRequest, db: sqlite3.Connection = Depends(get_db)
) -> BackwardStudyPlanRead:
    return academics_service.build_backward_study_plan(db, course_id, payload)


@router.get("/courses/{course_id}/study-plan", response_model=BackwardStudyPlanRead)
def get_course_study_plan(
    course_id: int, db: sqlite3.Connection = Depends(get_db)
) -> BackwardStudyPlanRead:
    return academics_service.get_saved_study_plan(db, course_id)


@router.post("/assessments", response_model=AssessmentRead, status_code=status.HTTP_201_CREATED)
def create_assessment(
    payload: AssessmentCreate, db: sqlite3.Connection = Depends(get_db)
) -> AssessmentRead:
    return academics_service.create_assessment(db, payload)


@router.get("/assessments", response_model=list[AssessmentRead])
def list_assessments(
    course_id: int | None = Query(default=None, gt=0),
    status_filter: AssessmentStatus | None = Query(default=None, alias="status"),
    db: sqlite3.Connection = Depends(get_db),
) -> list[AssessmentRead]:
    return academics_service.list_assessments(db, course_id=course_id, status=status_filter)


@router.patch("/assessments/{assessment_id}", response_model=AssessmentRead)
def update_assessment(
    assessment_id: int, payload: AssessmentUpdate, db: sqlite3.Connection = Depends(get_db)
) -> AssessmentRead:
    return academics_service.update_assessment(db, assessment_id, payload)


@router.delete("/assessments/{assessment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_assessment(assessment_id: int, db: sqlite3.Connection = Depends(get_db)) -> Response:
    academics_service.delete_assessment(db, assessment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/cgpa", response_model=CGPASummary)
def get_cgpa_summary(
    db: sqlite3.Connection = Depends(get_db),
    current_user: sqlite3.Row | None = Depends(get_optional_current_user),
) -> CGPASummary:
    official_cgpa = (
        float(current_user["current_cgpa"])
        if current_user is not None and current_user["current_cgpa"] is not None
        else None
    )
    return academics_service.get_cgpa_summary_from_db(db, official_cgpa=official_cgpa)


@router.post("/cgpa/target-sgpa", response_model=TargetSGPAResponse)
def compute_target_sgpa(
    payload: TargetSGPARequest,
    db: sqlite3.Connection = Depends(get_db),
    current_user: sqlite3.Row | None = Depends(get_optional_current_user),
) -> TargetSGPAResponse:
    official_cgpa = (
        float(current_user["current_cgpa"])
        if current_user is not None and current_user["current_cgpa"] is not None
        else None
    )
    current_cgpa = payload.current_cgpa
    completed_credits = payload.completed_credits
    if current_cgpa is None or completed_credits is None:
        summary = academics_service.get_cgpa_summary_from_db(db, official_cgpa=official_cgpa)
        resolved_cgpa = summary.official_cgpa if summary.official_cgpa is not None else summary.recorded_cgpa
        if resolved_cgpa is None or summary.completed_credits <= 0:
            raise ValidationDomainError(
                "Provide current_cgpa and completed_credits or record completed semesters first."
            )
        current_cgpa = current_cgpa if current_cgpa is not None else resolved_cgpa
        completed_credits = (
            completed_credits if completed_credits is not None else summary.completed_credits
        )

    return academics_service.calculate_required_sgpa(
        current_cgpa=current_cgpa,
        completed_credits=completed_credits,
        upcoming_credits=payload.upcoming_credits,
        target_cgpa=payload.target_cgpa,
    )


@router.post("/cgpa/endsem-targets", response_model=EndSemTargetsResponse)
def compute_endsem_targets(
    payload: EndSemTargetsRequest,
    db: sqlite3.Connection = Depends(get_db),
    current_user: sqlite3.Row | None = Depends(get_optional_current_user),
) -> EndSemTargetsResponse:
    official_cgpa = (
        float(current_user["current_cgpa"])
        if current_user is not None and current_user["current_cgpa"] is not None
        else None
    )
    return academics_service.compute_endsem_targets(db, payload, official_cgpa=official_cgpa)


@router.post("/teach/start", response_model=TeachingSessionRead, status_code=status.HTTP_201_CREATED)
async def start_teaching_session(
    payload: TeachStartRequest,
    db: sqlite3.Connection = Depends(get_db),
    ollama: OllamaClient = Depends(_get_ollama_client),
) -> TeachingSessionRead:
    return await teaching_service.start_teaching_session(db, payload, ollama)


@router.post("/teach/sessions/{session_id}/submit", response_model=TeachSubmitResponse)
async def submit_teaching_session(
    session_id: int,
    payload: TeachSubmitRequest,
    db: sqlite3.Connection = Depends(get_db),
    ollama: OllamaClient = Depends(_get_ollama_client),
) -> TeachSubmitResponse:
    return await teaching_service.submit_teaching_session(db, session_id, payload, ollama)


@router.get("/teach/due-reviews", response_model=list[WeakPointRead])
def get_due_weak_points(
    on_date: date | None = Query(default=None),
    topic_id: int | None = Query(default=None, gt=0),
    db: sqlite3.Connection = Depends(get_db),
) -> list[WeakPointRead]:
    return teaching_service.list_due_weak_points(db, on_date=on_date, topic_id=topic_id)


@router.post("/teach/weak-points/{weak_point_id}/review", response_model=WeakPointRead)
def review_weak_point(
    weak_point_id: int,
    payload: WeakPointReviewRequest,
    db: sqlite3.Connection = Depends(get_db),
) -> WeakPointRead:
    return teaching_service.review_weak_point(db, weak_point_id, payload)


@router.get("/weak-points", response_model=list[WeakPointRead])
def get_all_weak_points(
    course_id: int | None = Query(default=None, gt=0),
    topic_id: int | None = Query(default=None, gt=0),
    status_filter: str | None = Query(default=None, alias="status"),
    db: sqlite3.Connection = Depends(get_db),
) -> list[WeakPointRead]:
    return teaching_service.list_weak_points(
        db, course_id=course_id, topic_id=topic_id, status=status_filter
    )


@router.post("/study-sessions", response_model=StudySessionRead, status_code=status.HTTP_201_CREATED)
def log_study_session(
    payload: StudySessionCreate, db: sqlite3.Connection = Depends(get_db)
) -> StudySessionRead:
    return academics_service.create_study_session(db, payload)


@router.get("/study-sessions", response_model=list[StudySessionRead])
def get_study_sessions(
    course_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: sqlite3.Connection = Depends(get_db),
) -> list[StudySessionRead]:
    return academics_service.list_study_sessions(db, course_id=course_id, limit=limit)


@router.get("/internals", response_model=list[InternalMarksEntryRead])
def list_internal_marks(
    semester: int | None = Query(default=None, ge=1, le=16),
    session_label: str | None = Query(default=None, max_length=32),
    db: sqlite3.Connection = Depends(get_db),
) -> list[InternalMarksEntryRead]:
    return academics_service.list_internal_marks(db, semester=semester, session_label=session_label)


@router.post("/internals", response_model=InternalMarksEntryRead, status_code=status.HTTP_201_CREATED)
def upsert_internal_marks(
    payload: InternalMarksEntryCreate, db: sqlite3.Connection = Depends(get_db)
) -> InternalMarksEntryRead:
    return academics_service.upsert_internal_marks(db, payload)


@router.patch("/internals/{entry_id}", response_model=InternalMarksEntryRead)
def update_internal_marks(
    entry_id: int, payload: InternalMarksEntryUpdate, db: sqlite3.Connection = Depends(get_db)
) -> InternalMarksEntryRead:
    return academics_service.update_internal_marks(db, entry_id, payload)


@router.delete("/internals/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_internal_marks(entry_id: int, db: sqlite3.Connection = Depends(get_db)) -> Response:
    academics_service.delete_internal_marks(db, entry_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
