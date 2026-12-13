"""Placement tracker & coaching router: topics, practice, diagnostic, roadmap, mentor, interviews, companies, resume review."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime

from fastapi import APIRouter, Depends, Query, Response, status

from app.config import Settings, get_settings
from app.db import get_db
from app.schemas.placement import (
    CompanyStatus,
    CompanyTrackerCreate,
    CompanyTrackerRead,
    CompanyTrackerUpdate,
    DailyPracticeSetRead,
    DailyPracticeSubmitRequest,
    DiagnosticStartResponse,
    DiagnosticSubmitRequest,
    DiagnosticSubmitResponse,
    MentorRevealRequest,
    MentorSessionRead,
    MentorStartRequest,
    MockInterviewRespondRequest,
    MockInterviewSessionRead,
    MockInterviewStartRequest,
    MockResultCreate,
    MockResultRead,
    PlacementRoadmapRead,
    PlacementTopicCreate,
    PlacementTopicRead,
    PlacementTopicUpdate,
    PracticeLogCreate,
    PracticeLogRead,
    ResumeReviewRead,
    ResumeReviewRequest,
    RoadmapWeekToggleRequest,
    TopicCategory,
)
from app.services import placement_coach_service, placement_service, scheduler_service
from app.services.ollama_client import OllamaClient

router = APIRouter(prefix="/placement", tags=["placement"])


def _get_ollama_client(settings: Settings = Depends(get_settings)) -> OllamaClient:
    return OllamaClient(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        embed_model=settings.ollama_embed_model,
        timeout_seconds=settings.ollama_timeout_seconds,
    )


def _today_in_tz(settings: Settings) -> date:
    return datetime.now(scheduler_service.get_tz(settings.timezone)).date()


@router.post("/topics", response_model=PlacementTopicRead, status_code=status.HTTP_201_CREATED)
def create_topic(
    payload: PlacementTopicCreate, db: sqlite3.Connection = Depends(get_db)
) -> PlacementTopicRead:
    return placement_service.create_topic(db, payload)


@router.get("/topics", response_model=list[PlacementTopicRead])
def list_topics(
    category: TopicCategory | None = Query(default=None),
    db: sqlite3.Connection = Depends(get_db),
) -> list[PlacementTopicRead]:
    return placement_service.list_topics(db, category=category)


@router.patch("/topics/{topic_id}", response_model=PlacementTopicRead)
def update_topic(
    topic_id: int, payload: PlacementTopicUpdate, db: sqlite3.Connection = Depends(get_db)
) -> PlacementTopicRead:
    return placement_service.update_topic(db, topic_id, payload)


@router.delete("/topics/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_topic(topic_id: int, db: sqlite3.Connection = Depends(get_db)) -> Response:
    placement_service.delete_topic(db, topic_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/practice", response_model=PracticeLogRead, status_code=status.HTTP_201_CREATED)
def create_practice_log(
    payload: PracticeLogCreate, db: sqlite3.Connection = Depends(get_db)
) -> PracticeLogRead:
    return placement_service.create_practice_log(db, payload)


@router.get("/practice", response_model=list[PracticeLogRead])
def list_practice_logs(
    limit: int = Query(default=50, ge=1, le=200),
    db: sqlite3.Connection = Depends(get_db),
) -> list[PracticeLogRead]:
    return placement_service.list_practice_logs(db, limit=limit)


@router.post("/mocks", response_model=MockResultRead, status_code=status.HTTP_201_CREATED)
def create_mock_result(
    payload: MockResultCreate, db: sqlite3.Connection = Depends(get_db)
) -> MockResultRead:
    return placement_service.create_mock_result(db, payload)


@router.get("/mocks", response_model=list[MockResultRead])
def list_mock_results(db: sqlite3.Connection = Depends(get_db)) -> list[MockResultRead]:
    return placement_service.list_mock_results(db)


@router.post("/companies", response_model=CompanyTrackerRead, status_code=status.HTTP_201_CREATED)
def create_company(
    payload: CompanyTrackerCreate,
    current_cgpa: float | None = Query(default=None, ge=0.0, le=10.0),
    db: sqlite3.Connection = Depends(get_db),
) -> CompanyTrackerRead:
    return placement_service.create_company(db, payload, current_cgpa=current_cgpa)


@router.get("/companies", response_model=list[CompanyTrackerRead])
def list_companies(
    status_filter: CompanyStatus | None = Query(default=None, alias="status"),
    current_cgpa: float | None = Query(default=None, ge=0.0, le=10.0),
    db: sqlite3.Connection = Depends(get_db),
) -> list[CompanyTrackerRead]:
    return placement_service.list_companies(db, status=status_filter, current_cgpa=current_cgpa)


@router.patch("/companies/{company_id}", response_model=CompanyTrackerRead)
def update_company(
    company_id: int,
    payload: CompanyTrackerUpdate,
    current_cgpa: float | None = Query(default=None, ge=0.0, le=10.0),
    db: sqlite3.Connection = Depends(get_db),
) -> CompanyTrackerRead:
    return placement_service.update_company(db, company_id, payload, current_cgpa=current_cgpa)


@router.delete("/companies/{company_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_company(company_id: int, db: sqlite3.Connection = Depends(get_db)) -> Response:
    placement_service.delete_company(db, company_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/summary")
def get_placement_summary(db: sqlite3.Connection = Depends(get_db)) -> dict[str, object]:
    return placement_service.get_placement_summary(db)


@router.post("/diagnostic/start", response_model=DiagnosticStartResponse, status_code=status.HTTP_201_CREATED)
def start_diagnostic(db: sqlite3.Connection = Depends(get_db)) -> DiagnosticStartResponse:
    return placement_coach_service.start_diagnostic(db)


@router.post("/diagnostic/{diagnostic_id}/submit", response_model=DiagnosticSubmitResponse)
async def submit_diagnostic(
    diagnostic_id: int,
    payload: DiagnosticSubmitRequest,
    db: sqlite3.Connection = Depends(get_db),
    ollama: OllamaClient = Depends(_get_ollama_client),
) -> DiagnosticSubmitResponse:
    return await placement_coach_service.submit_diagnostic(db, diagnostic_id, payload, ollama)


@router.get("/roadmap", response_model=PlacementRoadmapRead)
def get_latest_roadmap(db: sqlite3.Connection = Depends(get_db)) -> PlacementRoadmapRead:
    return placement_coach_service.get_latest_roadmap(db)


@router.patch("/roadmap/weeks/{week_number}", response_model=PlacementRoadmapRead)
def toggle_roadmap_week(
    week_number: int,
    payload: RoadmapWeekToggleRequest,
    db: sqlite3.Connection = Depends(get_db),
) -> PlacementRoadmapRead:
    return placement_coach_service.toggle_roadmap_week(db, week_number, payload.completed)


@router.post("/daily-practice/generate", response_model=DailyPracticeSetRead)
def generate_daily_practice(
    practice_date: date | None = Query(default=None),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DailyPracticeSetRead:
    target = practice_date or _today_in_tz(settings)
    return placement_coach_service.generate_daily_practice_set(db, practice_date=target)


@router.get("/daily-practice/today", response_model=DailyPracticeSetRead)
def get_today_daily_practice(
    practice_date: date | None = Query(default=None),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DailyPracticeSetRead:
    target = practice_date or _today_in_tz(settings)
    return placement_coach_service.get_daily_practice_set(db, target)


@router.post("/daily-practice/{practice_date}/submit", response_model=DailyPracticeSetRead)
def submit_daily_practice(
    practice_date: date,
    payload: DailyPracticeSubmitRequest,
    db: sqlite3.Connection = Depends(get_db),
) -> DailyPracticeSetRead:
    return placement_coach_service.submit_daily_practice_results(db, practice_date, payload)


@router.get("/mentor", response_model=list[MentorSessionRead])
def list_coding_mentor_sessions(
    limit: int = Query(default=15, ge=1, le=50),
    db: sqlite3.Connection = Depends(get_db),
) -> list[MentorSessionRead]:
    return placement_coach_service.list_mentor_sessions(db, limit=limit)


@router.post("/mentor/start", response_model=MentorSessionRead, status_code=status.HTTP_201_CREATED)
def start_coding_mentor(
    payload: MentorStartRequest,
    db: sqlite3.Connection = Depends(get_db),
) -> MentorSessionRead:
    return placement_coach_service.start_mentor_session(db, payload)


@router.post("/mentor/{session_id}/reveal", response_model=MentorSessionRead)
async def reveal_mentor_stage(
    session_id: int,
    payload: MentorRevealRequest,
    db: sqlite3.Connection = Depends(get_db),
    ollama: OllamaClient = Depends(_get_ollama_client),
) -> MentorSessionRead:
    return await placement_coach_service.reveal_mentor_stage(db, session_id, payload, ollama)


@router.get("/interviews", response_model=list[MockInterviewSessionRead])
def list_mock_interviews(
    limit: int = Query(default=20, ge=1, le=50),
    db: sqlite3.Connection = Depends(get_db),
) -> list[MockInterviewSessionRead]:
    return placement_coach_service.list_mock_interviews(db, limit=limit)


@router.post("/interviews/start", response_model=MockInterviewSessionRead, status_code=status.HTTP_201_CREATED)
async def start_mock_interview(
    payload: MockInterviewStartRequest,
    db: sqlite3.Connection = Depends(get_db),
    ollama: OllamaClient = Depends(_get_ollama_client),
) -> MockInterviewSessionRead:
    return await placement_coach_service.start_mock_interview(db, payload, ollama)


@router.post("/interviews/{session_id}/respond", response_model=MockInterviewSessionRead)
async def respond_mock_interview(
    session_id: int,
    payload: MockInterviewRespondRequest,
    db: sqlite3.Connection = Depends(get_db),
    ollama: OllamaClient = Depends(_get_ollama_client),
) -> MockInterviewSessionRead:
    return await placement_coach_service.respond_mock_interview(db, session_id, payload, ollama)


@router.post("/resume-review", response_model=ResumeReviewRead, status_code=status.HTTP_201_CREATED)
async def review_resume(
    payload: ResumeReviewRequest,
    db: sqlite3.Connection = Depends(get_db),
    ollama: OllamaClient = Depends(_get_ollama_client),
) -> ResumeReviewRead:
    return await placement_coach_service.review_resume(db, payload, ollama)


@router.get("/resume-reviews", response_model=list[ResumeReviewRead])
def list_resume_reviews(
    limit: int = Query(default=10, ge=1, le=50),
    db: sqlite3.Connection = Depends(get_db),
) -> list[ResumeReviewRead]:
    return placement_coach_service.list_resume_reviews(db, limit=limit)
