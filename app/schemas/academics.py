"""Academic records, assessments, and CGPA schemas."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

CourseStatus = Literal["upcoming", "ongoing", "completed"]
SemesterStatus = Literal["completed", "in_progress"]
AssessmentKind = Literal["exam", "midterm", "quiz", "assignment", "lab", "project", "other"]
AssessmentStatus = Literal["upcoming", "completed", "missed"]


class SemesterRecordCreate(BaseModel):
    semester: int = Field(..., ge=1, le=16)
    total_credits: float = Field(..., gt=0.0, le=300.0)
    earned_credits: float | None = Field(default=None, ge=0.0, le=300.0)
    sgpa: float = Field(..., ge=0.0, le=10.0)
    cumulative_cgpa: float | None = Field(default=None, ge=0.0, le=10.0)
    status: SemesterStatus = "completed"
    notes: str = Field(default="", max_length=1000)


class SemesterRecordUpdate(BaseModel):
    total_credits: float | None = Field(default=None, gt=0.0, le=300.0)
    earned_credits: float | None = Field(default=None, ge=0.0, le=300.0)
    sgpa: float | None = Field(default=None, ge=0.0, le=10.0)
    cumulative_cgpa: float | None = Field(default=None, ge=0.0, le=10.0)
    status: SemesterStatus | None = None
    notes: str | None = Field(default=None, max_length=1000)


class SemesterRecordRead(BaseModel):
    id: int
    semester: int
    total_credits: float
    earned_credits: float | None = None
    sgpa: float
    cumulative_cgpa: float | None = None
    status: SemesterStatus
    notes: str
    created_at: str
    updated_at: str


class CourseCreate(BaseModel):
    code: str = Field(..., min_length=2, max_length=32)
    name: str = Field(..., min_length=1, max_length=200)
    credits: float = Field(..., ge=0.0, le=20.0)
    semester: int = Field(..., ge=1, le=16)
    grade_point: float | None = Field(default=None, ge=0.0, le=10.0)
    study_hours_estimate: float | None = Field(default=None, gt=0.0, le=500.0)
    is_retake: bool = False
    status: CourseStatus = "ongoing"


class CourseUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=2, max_length=32)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    credits: float | None = Field(default=None, ge=0.0, le=20.0)
    semester: int | None = Field(default=None, ge=1, le=16)
    grade_point: float | None = Field(default=None, ge=0.0, le=10.0)
    study_hours_estimate: float | None = Field(default=None, gt=0.0, le=500.0)
    is_retake: bool | None = None
    status: CourseStatus | None = None


class CourseRead(BaseModel):
    id: int
    code: str
    name: str
    credits: float
    semester: int
    grade_point: float | None
    study_hours_estimate: float | None = None
    is_retake: bool = False
    status: CourseStatus
    internal_earned_weightage: float | None = None
    assignment_earned_weightage: float | None = None
    completed_weightage: float = 0.0
    estimated_percentage: float | None = None
    estimated_grade_point: float | None = None
    created_at: str
    updated_at: str


class AssessmentCreate(BaseModel):
    course_id: int = Field(..., gt=0)
    title: str = Field(..., min_length=1, max_length=200)
    kind: AssessmentKind = "exam"
    exam_date: date | None = None
    marks_obtained: float | None = Field(default=None, ge=0.0)
    max_marks: float = Field(..., gt=0.0, le=1000.0)
    weightage: float = Field(..., ge=0.0, le=100.0)
    status: AssessmentStatus = "upcoming"
    notes: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def validate_marks_within_max(self) -> AssessmentCreate:
        if self.marks_obtained is not None and self.marks_obtained > self.max_marks:
            raise ValueError("marks_obtained cannot exceed max_marks")
        return self


class AssessmentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    kind: AssessmentKind | None = None
    exam_date: date | None = None
    marks_obtained: float | None = Field(default=None, ge=0.0)
    max_marks: float | None = Field(default=None, gt=0.0, le=1000.0)
    weightage: float | None = Field(default=None, ge=0.0, le=100.0)
    status: AssessmentStatus | None = None
    notes: str | None = Field(default=None, max_length=1000)


class AssessmentRead(BaseModel):
    id: int
    course_id: int
    course_code: str | None = None
    course_name: str | None = None
    title: str
    kind: AssessmentKind
    exam_date: str | None
    marks_obtained: float | None
    max_marks: float
    weightage: float
    status: AssessmentStatus
    notes: str
    created_at: str
    updated_at: str


class SemesterBreakdown(BaseModel):
    semester: int
    credits: float
    earned_credits: float | None = None
    sgpa: float
    cumulative_cgpa: float | None = None
    source: Literal["semester_record", "courses_explicit", "courses_projected"]


class CGPASummary(BaseModel):
    recorded_cgpa: float | None
    recorded_cgpa_3dp: float | None = None
    official_cgpa: float | None = None
    projected_cgpa: float | None
    completed_credits: float
    projected_total_credits: float
    semesters: list[SemesterBreakdown]


class TargetSGPARequest(BaseModel):
    target_cgpa: float = Field(..., ge=0.0, le=10.0)
    upcoming_credits: float = Field(..., gt=0.0, le=60.0)
    current_cgpa: float | None = Field(default=None, ge=0.0, le=10.0)
    completed_credits: float | None = Field(default=None, gt=0.0, le=300.0)


class TargetSGPAResponse(BaseModel):
    current_cgpa: float
    completed_credits: float
    upcoming_credits: float
    target_cgpa: float
    required_sgpa: float
    is_feasible: bool
    max_possible_cgpa: float


class GradingBand(BaseModel):
    min_percentage: float = Field(..., ge=0.0, le=100.0)
    grade_point: float = Field(..., ge=0.0, le=10.0)
    letter_grade: str = Field(..., min_length=1, max_length=10)


class GradingScaleUpdate(BaseModel):
    bands: list[GradingBand] = Field(..., min_length=2, max_length=20)


class EndSemTargetsRequest(BaseModel):
    semester: int = Field(..., ge=1, le=16)
    target_sgpa: float | None = Field(default=None, ge=0.0, le=10.0)
    target_cgpa: float | None = Field(default=None, ge=0.0, le=10.0)
    endsem_weightage_default: float = Field(default=50.0, gt=0.0, le=100.0)
    endsem_max_marks_default: float = Field(default=100.0, gt=0.0, le=1000.0)
    min_endsem_pass_percentage: float = Field(default=0.0, ge=0.0, le=100.0)

    @model_validator(mode="after")
    def validate_target_present(self) -> EndSemTargetsRequest:
        if self.target_sgpa is None and self.target_cgpa is None:
            raise ValueError("Provide either target_sgpa or target_cgpa")
        return self


class CourseEndSemTarget(BaseModel):
    course_id: int
    code: str
    name: str
    credits: float
    earned_weighted_points: float
    completed_weightage: float
    endsem_weightage: float
    endsem_max_marks: float
    target_grade_point: float
    target_letter_grade: str
    min_total_percentage: float
    needed_endsem_marks: float
    needed_endsem_percentage: float
    is_achievable: bool
    working: str


class EndSemTargetsResponse(BaseModel):
    semester: int
    semester_credits: float
    target_sgpa: float
    target_cgpa: float | None = None
    achieved_sgpa_with_plan: float
    is_feasible: bool
    courses: list[CourseEndSemTarget]
    working: list[str]


class CourseROIRank(BaseModel):
    rank: int
    course_id: int
    code: str
    name: str
    credits: float
    remaining_marks_available: float
    estimated_effort_hours: float
    effort_source: Literal["course_estimate", "topics_sum", "default_heuristic"]
    marks_per_hour: float
    credit_weighted_marks_per_hour: float
    reason: str


class CourseTopicCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    order_index: int = Field(default=0, ge=0, le=500)
    estimated_minutes: int = Field(default=45, gt=0, le=600)
    mastery_level: int = Field(default=0, ge=0, le=100)
    notes: str = Field(default="", max_length=1000)


class CourseTopicUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    order_index: int | None = Field(default=None, ge=0, le=500)
    estimated_minutes: int | None = Field(default=None, gt=0, le=600)
    mastery_level: int | None = Field(default=None, ge=0, le=100)
    notes: str | None = Field(default=None, max_length=1000)


class CourseTopicRead(BaseModel):
    id: int
    course_id: int
    name: str
    order_index: int
    estimated_minutes: int
    mastery_level: int
    notes: str
    created_at: str
    updated_at: str


class StudyPlanRequest(BaseModel):
    exam_date: date | None = None
    start_date: date | None = None
    topics: list[str] = Field(default_factory=list)
    past_papers_count: int = Field(default=2, ge=1, le=10)
    revision_cycles: int = Field(default=2, ge=1, le=5)


class StudyPlanDay(BaseModel):
    study_date: str
    days_before_exam: int
    phase: Literal["topic_study", "revision_cycle", "past_paper"]
    items: list[str]
    recommended_minutes: int


class BackwardStudyPlanRead(BaseModel):
    course_id: int
    course_code: str
    course_name: str
    exam_date: str
    start_date: str
    days_until_exam: int
    topics_count: int
    schedule: list[StudyPlanDay]
    first_action: str
    summary_text: str


class QuizQuestion(BaseModel):
    question: str
    expected_answer: str


class TeachStartRequest(BaseModel):
    topic_id: int | None = Field(default=None, gt=0)
    course_id: int | None = Field(default=None, gt=0)
    topic_name: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="after")
    def validate_topic_ref(self) -> TeachStartRequest:
        if self.topic_id is None and (self.course_id is None or not self.topic_name):
            raise ValueError("Provide topic_id or both course_id and topic_name")
        return self


class WeakPointRead(BaseModel):
    id: int
    topic_id: int | None = None
    placement_category: str | None = None
    source_kind: str = "course_topic"
    topic_name: str | None = None
    session_id: int | None = None
    question: str
    student_answer: str
    expected_answer: str
    gap_explanation: str
    interval_step: int
    interval_days: int
    next_review_date: str
    review_count: int
    status: Literal["active", "mastered"]
    last_reviewed_at: str | None = None
    created_at: str


class TeachingSessionRead(BaseModel):
    id: int
    topic_id: int
    topic_name: str
    explanation: str
    questions: list[QuizQuestion]
    due_weak_points: list[WeakPointRead] = Field(default_factory=list)
    source: str
    status: Literal["awaiting_answers", "completed"]
    created_at: str


class TeachSubmitRequest(BaseModel):
    answers: list[str] = Field(..., min_length=1, max_length=10)
    grades: list[bool] | None = None
    review_date: date | None = None


class QuizEvaluationItem(BaseModel):
    question: str
    student_answer: str
    expected_answer: str
    is_correct: bool
    feedback: str


class TeachSubmitResponse(BaseModel):
    session_id: int
    topic_id: int
    topic_name: str
    score: int
    total_questions: int
    new_mastery_level: int
    evaluations: list[QuizEvaluationItem]
    scheduled_weak_points: list[WeakPointRead]


class WeakPointReviewRequest(BaseModel):
    recalled_correctly: bool
    student_answer: str = Field(default="", max_length=2000)
    review_date: date | None = None


StudySessionMode = Literal["pomodoro", "revision", "deep_work"]


class StudySessionCreate(BaseModel):
    course_id: int = Field(..., gt=0)
    topic_id: int | None = Field(default=None, gt=0)
    duration_minutes: int = Field(..., gt=0, le=600)
    mode: StudySessionMode = "pomodoro"
    notes: str = Field(default="", max_length=1000)


class StudySessionRead(BaseModel):
    id: int
    course_id: int
    course_code: str | None = None
    course_name: str | None = None
    topic_id: int | None = None
    topic_name: str | None = None
    duration_minutes: int
    mode: StudySessionMode
    notes: str
    logged_at: str


class InternalMarksEntryCreate(BaseModel):
    session_label: str = Field(default="DEC-26", min_length=1, max_length=32)
    semester: int = Field(..., ge=1, le=16)
    course_code: str = Field(..., min_length=1, max_length=32)
    course_name: str = Field(..., min_length=1, max_length=200)
    cat1: float | None = Field(default=None, ge=0.0, le=100.0)
    assign1: float | None = Field(default=None, ge=0.0, le=100.0)
    cat2: float | None = Field(default=None, ge=0.0, le=100.0)
    assign2: float | None = Field(default=None, ge=0.0, le=100.0)
    cat3: float | None = Field(default=None, ge=0.0, le=100.0)
    assign3: float | None = Field(default=None, ge=0.0, le=100.0)
    model_exam: float | None = Field(default=None, ge=0.0, le=100.0)
    subid: int = Field(default=1, ge=1, le=10)
    courseno: str = Field(default="", max_length=32)


class InternalMarksEntryUpdate(BaseModel):
    session_label: str | None = Field(default=None, min_length=1, max_length=32)
    semester: int | None = Field(default=None, ge=1, le=16)
    course_code: str | None = Field(default=None, min_length=1, max_length=32)
    course_name: str | None = Field(default=None, min_length=1, max_length=200)
    cat1: float | None = Field(default=None, ge=0.0, le=100.0)
    assign1: float | None = Field(default=None, ge=0.0, le=100.0)
    cat2: float | None = Field(default=None, ge=0.0, le=100.0)
    assign2: float | None = Field(default=None, ge=0.0, le=100.0)
    cat3: float | None = Field(default=None, ge=0.0, le=100.0)
    assign3: float | None = Field(default=None, ge=0.0, le=100.0)
    model_exam: float | None = Field(default=None, ge=0.0, le=100.0)
    subid: int | None = Field(default=None, ge=1, le=10)
    courseno: str | None = Field(default=None, max_length=32)


class InternalMarksEntryRead(BaseModel):
    id: int
    session_label: str
    semester: int
    course_code: str
    course_name: str
    cat1: float | None = None
    assign1: float | None = None
    cat2: float | None = None
    assign2: float | None = None
    cat3: float | None = None
    assign3: float | None = None
    model_exam: float | None = None
    subid: int
    courseno: str
    cat_avg_50: float | None = None
    assign_avg_50: float | None = None
    fa_out_of_40: float | None = None
    created_at: str
    updated_at: str
