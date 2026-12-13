"""Placement preparation, diagnostic, roadmap, coding mentor, mock interview, and resume review schemas."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

TopicCategory = Literal[
    "aptitude",
    "dsa",
    "core_cs",
    "sql",
    "hr",
    "communication",
    "ai_ml",
    "fullstack",
    "system_design",
    "other",
]
TopicStatus = Literal["not_started", "learning", "practicing", "confident"]
Difficulty = Literal["easy", "medium", "hard"]
CompanyStatus = Literal["target", "applied", "oa", "interview", "offer", "rejected"]
MentorStage = Literal["hint_1", "hint_2", "approach", "code"]
InterviewType = Literal["dsa", "core_cs", "sql", "hr", "communication", "mixed"]


class PlacementTopicCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    category: TopicCategory = "dsa"
    proficiency: int = Field(default=0, ge=0, le=100)
    status: TopicStatus = "not_started"
    target_date: date | None = None
    notes: str = Field(default="", max_length=1000)


class PlacementTopicUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    category: TopicCategory | None = None
    proficiency: int | None = Field(default=None, ge=0, le=100)
    status: TopicStatus | None = None
    target_date: date | None = None
    notes: str | None = Field(default=None, max_length=1000)


class PlacementTopicRead(BaseModel):
    id: int
    name: str
    category: TopicCategory
    proficiency: int
    status: TopicStatus
    target_date: str | None
    notes: str
    created_at: str
    updated_at: str


class PracticeLogCreate(BaseModel):
    topic_id: int | None = Field(default=None, gt=0)
    category: TopicCategory = "dsa"
    title: str = Field(..., min_length=1, max_length=200)
    platform: str = Field(default="local", min_length=1, max_length=80)
    difficulty: Difficulty = "medium"
    minutes_spent: int = Field(..., gt=0, le=600)
    solved: bool = True
    solved_without_ai: bool = True
    notes: str = Field(default="", max_length=1000)


class PracticeLogRead(BaseModel):
    id: int
    topic_id: int | None
    topic_name: str | None = None
    category: TopicCategory
    title: str
    platform: str
    difficulty: Difficulty
    minutes_spent: int
    solved: bool
    solved_without_ai: bool
    notes: str
    logged_at: str


class MockResultCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    company_or_type: str = Field(default="general", min_length=1, max_length=100)
    mock_date: date
    score: float = Field(..., ge=0.0)
    max_score: float = Field(..., gt=0.0, le=1000.0)
    weak_areas: str = Field(default="", max_length=500)
    notes: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def validate_score(self) -> MockResultCreate:
        if self.score > self.max_score:
            raise ValueError("score cannot exceed max_score")
        return self


class MockResultRead(BaseModel):
    id: int
    title: str
    company_or_type: str
    mock_date: str
    score: float
    max_score: float
    percentage: float
    weak_areas: str
    notes: str
    created_at: str


class CompanyTrackerCreate(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=150)
    role: str = Field(..., min_length=1, max_length=150)
    status: CompanyStatus = "target"
    min_cgpa: float | None = Field(default=None, ge=0.0, le=10.0)
    deadline_date: date | None = None
    rounds: list[str] = Field(default_factory=list)
    ctc_lpa: float | None = Field(default=None, ge=0.0, le=500.0)
    notes: str = Field(default="", max_length=1000)


class CompanyTrackerUpdate(BaseModel):
    company_name: str | None = Field(default=None, min_length=1, max_length=150)
    role: str | None = Field(default=None, min_length=1, max_length=150)
    status: CompanyStatus | None = None
    min_cgpa: float | None = Field(default=None, ge=0.0, le=10.0)
    deadline_date: date | None = None
    rounds: list[str] | None = None
    ctc_lpa: float | None = Field(default=None, ge=0.0, le=500.0)
    notes: str | None = Field(default=None, max_length=1000)


class CompanyTrackerRead(BaseModel):
    id: int
    company_name: str
    role: str
    status: CompanyStatus
    min_cgpa: float | None
    deadline_date: str | None
    rounds: list[str] = Field(default_factory=list)
    ctc_lpa: float | None
    notes: str
    meets_cutoff: bool | None = None
    cutoff_warning: str | None = None
    deadline_reminder: str | None = None
    created_at: str
    updated_at: str


class DiagnosticQuestion(BaseModel):
    index: int
    category: Literal["aptitude", "dsa", "core_cs", "sql", "hr", "communication"]
    prompt: str


class DiagnosticStartResponse(BaseModel):
    diagnostic_id: int
    total_questions: int
    questions: list[DiagnosticQuestion]
    created_at: str


class DiagnosticSubmitRequest(BaseModel):
    answers: list[str] = Field(..., min_length=15, max_length=15)
    grades: list[bool] | None = None


class TopicDiagnosticScore(BaseModel):
    category: str
    correct: int
    total: int
    percentage: float


class RoadmapWeek(BaseModel):
    week_number: int
    focus_categories: list[str]
    goals: list[str]
    daily_drill: str


class PlacementRoadmapRead(BaseModel):
    id: int
    diagnostic_id: int | None
    weeks: list[RoadmapWeek]
    completed_weeks: list[int] = Field(default_factory=list)
    summary_text: str
    created_at: str


class RoadmapWeekToggleRequest(BaseModel):
    completed: bool


class DiagnosticSubmitResponse(BaseModel):
    diagnostic_id: int
    overall_percentage: float
    topic_scores: list[TopicDiagnosticScore]
    roadmap: PlacementRoadmapRead
    scheduled_weak_points: list[dict[str, object]] = Field(default_factory=list)


class DailyPracticeItem(BaseModel):
    category: Literal["aptitude", "dsa", "core_cs"]
    difficulty: Difficulty
    title: str
    prompt: str
    difficulty_reason: str


class DailyPracticeSetRead(BaseModel):
    practice_date: str
    items: list[DailyPracticeItem]
    status: Literal["pending", "completed"]
    created_at: str


class DailyPracticeResultItem(BaseModel):
    category: Literal["aptitude", "dsa", "core_cs"]
    solved: bool
    solved_without_ai: bool = True
    minutes_spent: int = Field(default=20, gt=0, le=300)
    notes: str = Field(default="", max_length=500)


class DailyPracticeSubmitRequest(BaseModel):
    results: list[DailyPracticeResultItem] = Field(..., min_length=1, max_length=3)


class MentorStartRequest(BaseModel):
    problem_title: str = Field(..., min_length=1, max_length=200)
    problem_statement: str = Field(..., min_length=5, max_length=4000)
    language: str = Field(default="python", min_length=1, max_length=40)
    student_attempt: str = Field(default="", max_length=4000)


class MentorRevealRequest(BaseModel):
    requested_stage: MentorStage | None = None
    student_update: str = Field(default="", max_length=4000)


class MentorSessionRead(BaseModel):
    id: int
    problem_title: str
    language: str
    stage_unlocked: int
    current_stage_name: str
    next_stage_name: str | None
    revealed_content: dict[str, str]
    guidance_message: str
    created_at: str


class MockInterviewStartRequest(BaseModel):
    interview_type: InterviewType = "mixed"
    target_role: str = Field(default="Software Engineer", min_length=1, max_length=150)
    company_name: str = Field(default="", max_length=150)
    max_questions: int = Field(default=3, ge=2, le=6)


class InterviewTurn(BaseModel):
    question_number: int
    question: str
    answer: str


class InterviewFeedback(BaseModel):
    correctness_score: int = Field(..., ge=0, le=10)
    correctness_feedback: str
    clarity_score: int = Field(..., ge=0, le=10)
    clarity_feedback: str
    confidence_score: int = Field(..., ge=0, le=10)
    confidence_feedback: str
    overall_verdict: str


class MockInterviewRespondRequest(BaseModel):
    answer: str = Field(..., min_length=1, max_length=5000)
    finish_now: bool = False


class MockInterviewSessionRead(BaseModel):
    id: int
    interview_type: InterviewType
    target_role: str
    company_name: str
    status: Literal["in_progress", "completed"]
    questions_asked: int
    max_questions: int
    current_question: str | None
    turns: list[InterviewTurn]
    feedback: InterviewFeedback | None = None
    created_at: str
    completed_at: str | None = None


class ResumeReviewRequest(BaseModel):
    resume_text: str = Field(..., min_length=20, max_length=20000)
    target_role: str = Field(default="AI/ML and Full Stack Developer", min_length=2, max_length=150)


class ResumeLineFix(BaseModel):
    line_number: int
    original_line: str
    issue: str
    suggested_fix: str
    priority: Literal["high", "medium", "low"]


class ResumeReviewRead(BaseModel):
    id: int
    target_role: str
    total_lines_checked: int
    fixes: list[ResumeLineFix]
    summary: str
    source: str
    created_at: str
