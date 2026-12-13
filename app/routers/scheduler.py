"""Scheduler router: morning plans, evening check-ins, and weekly reviews."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime

from fastapi import APIRouter, Depends, Query

from app.config import Settings, get_settings
from app.db import get_db
from app.schemas.scheduler import (
    DailyPlanRead,
    DailyReviewRead,
    ReviewSubmissionRequest,
    StreakRead,
    WeeklyReviewRead,
)
from app.services import scheduler_service

router = APIRouter(prefix="/scheduler", tags=["scheduler"])


def _today_in_tz(settings: Settings) -> date:
    return datetime.now(scheduler_service.get_tz(settings.timezone)).date()


@router.post("/run-morning", response_model=DailyPlanRead)
def trigger_morning_plan(
    plan_date: date | None = Query(default=None),
    budget_minutes: int | None = Query(default=None, ge=15, le=960),
    free_hours: float | None = Query(default=None, gt=0.25, le=16.0),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DailyPlanRead:
    target = plan_date or _today_in_tz(settings)
    budget = budget_minutes if budget_minutes is not None else settings.daily_study_budget_minutes
    return scheduler_service.generate_daily_plan(
        db,
        plan_date=target,
        budget_minutes=budget,
        free_hours=free_hours,
    )


@router.get("/plan/today", response_model=DailyPlanRead)
def get_today_plan(
    plan_date: date | None = Query(default=None),
    auto_generate: bool = Query(default=False),
    free_hours: float | None = Query(default=None, gt=0.25, le=16.0),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DailyPlanRead:
    target = plan_date or _today_in_tz(settings)
    if auto_generate:
        has_plan = (
            db.execute("SELECT 1 FROM daily_plans WHERE plan_date = ?", (target.isoformat(),)).fetchone()
            is not None
        )
        if not has_plan:
            return scheduler_service.generate_daily_plan(
                db,
                plan_date=target,
                budget_minutes=settings.daily_study_budget_minutes,
                free_hours=free_hours,
            )
    return scheduler_service.get_daily_plan(db, target)


@router.get("/streak", response_model=StreakRead)
def get_streak(
    reference_date: date | None = Query(default=None),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StreakRead:
    target = reference_date or _today_in_tz(settings)
    return scheduler_service.get_study_streak(
        db, reference_date=target, timezone_name=settings.timezone
    )


@router.post("/rollover")
def run_rollover(
    current_date: date | None = Query(default=None),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, int]:
    target = current_date or _today_in_tz(settings)
    return scheduler_service.ensure_daily_rollover(db, current_date=target)


@router.post("/run-evening", response_model=DailyReviewRead)
def trigger_evening_review(
    review_date: date | None = Query(default=None),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DailyReviewRead:
    target = review_date or _today_in_tz(settings)
    return scheduler_service.generate_evening_review(db, review_date=target)


@router.get("/review/today", response_model=DailyReviewRead)
def get_today_review(
    review_date: date | None = Query(default=None),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DailyReviewRead:
    target = review_date or _today_in_tz(settings)
    return scheduler_service.get_evening_review(db, target)


@router.get("/reviews/pending", response_model=list[DailyReviewRead])
def get_pending_reviews(db: sqlite3.Connection = Depends(get_db)) -> list[DailyReviewRead]:
    return scheduler_service.list_pending_reviews(db)


@router.post("/reviews/{review_date}/submit", response_model=DailyReviewRead)
def submit_review(
    review_date: date,
    payload: ReviewSubmissionRequest,
    db: sqlite3.Connection = Depends(get_db),
) -> DailyReviewRead:
    return scheduler_service.submit_evening_review(
        db,
        review_date=review_date,
        reflection=payload.reflection,
        completed_task_ids=payload.completed_task_ids,
        reschedule_to=payload.reschedule_incomplete_to,
        auto_move_to_tomorrow=payload.auto_move_to_tomorrow,
    )


@router.get("/weekly-review", response_model=WeeklyReviewRead)
def get_weekly_review(
    week_end: date | None = Query(default=None),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> WeeklyReviewRead:
    target = week_end or _today_in_tz(settings)
    return scheduler_service.generate_weekly_review(db, week_end=target)
