"""Daily scheduler (7 AM plan, 9 PM check-in, overload detection, weekly review) schemas."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class PlannedTaskItem(BaseModel):
    task_id: int
    title: str
    course_category: str
    priority: str
    due_date: str | None
    estimated_minutes: int
    marks_weightage: float = 0.0
    score: float
    tier: Literal["must_do", "should_do"] = "must_do"
    status: str = "pending"
    slip_count: int = 0
    explanation: str
    reason: str


class UpcomingExamItem(BaseModel):
    assessment_id: int
    course_code: str
    course_name: str
    title: str
    exam_date: str
    days_remaining: int
    weightage: float


class OverloadRecommendation(BaseModel):
    task_id: int
    title: str
    estimated_minutes: int
    action: Literal["move", "drop"]
    suggested_date: str | None
    reason: str


class OverloadReport(BaseModel):
    is_overloaded: bool
    available_hours: float
    estimated_hours: float
    excess_hours: float
    message: str
    recommendations: list[OverloadRecommendation]


class DailyPlanRead(BaseModel):
    plan_date: str
    free_hours: float
    budget_minutes: int
    total_estimated_minutes: int
    must_do: list[PlannedTaskItem]
    should_do: list[PlannedTaskItem]
    tasks: list[PlannedTaskItem]
    upcoming_exams: list[UpcomingExamItem]
    overload: OverloadReport
    placement_focus: str | None
    first_action: str
    summary_text: str
    created_at: str


class IncompleteTaskItem(BaseModel):
    task_id: int
    title: str
    course_category: str
    priority: str
    due_date: str | None
    estimated_minutes: int
    slip_count: int = 0


class DailyReviewRead(BaseModel):
    review_date: str
    completed_count: int
    incomplete_count: int
    prompt_text: str
    follow_up_question: str | None = None
    repeated_slip_tasks: list[IncompleteTaskItem] = Field(default_factory=list)
    incomplete_tasks: list[IncompleteTaskItem]
    user_reflection: str | None
    status: Literal["pending_review", "reviewed"]
    created_at: str
    reviewed_at: str | None


class ReviewSubmissionRequest(BaseModel):
    reflection: str = Field(..., min_length=1, max_length=2000)
    completed_task_ids: list[int] = Field(default_factory=list)
    reschedule_incomplete_to: date | None = None
    auto_move_to_tomorrow: bool = True


class SubjectTimeBreakdown(BaseModel):
    subject: str
    completed_tasks: int
    minutes: int
    hours: float


class DailyReviewDayPoint(BaseModel):
    date: str
    label: str
    completed_count: int
    minutes: int


class WeeklyReviewRead(BaseModel):
    week_start: str
    week_end: str
    total_tasks: int
    completed_tasks: int
    completion_rate_percent: float
    total_minutes_spent: int
    time_spent_per_subject: list[SubjectTimeBreakdown]
    daily_breakdown: list[DailyReviewDayPoint] = Field(default_factory=list)
    habit_to_fix: str
    evidence: str
    summary_text: str


class StreakRead(BaseModel):
    current_streak_days: int
    longest_streak_days: int
    completed_today: int
    completed_this_week: int
