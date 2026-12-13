"""Authentication and 4-step onboarding Pydantic schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.schemas.academics import GradingBand


class SignupRequest(BaseModel):
    email: EmailStr
    name: str = Field(..., min_length=1, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)
    remember_me: bool = True


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=10, max_length=300)
    new_password: str = Field(..., min_length=8, max_length=128)


class VerifyEmailRequest(BaseModel):
    token: str = Field(..., min_length=10, max_length=300)


class UserRead(BaseModel):
    id: int
    email: str
    name: str
    email_verified: bool
    college: str
    year_of_study: str
    current_cgpa: float | None = None
    target_cgpa: float | None = None
    weekly_free_hours: float | None = None
    best_study_time: str
    onboarding_completed: bool
    created_at: str


class AuthResponse(BaseModel):
    user: UserRead
    csrf_token: str
    access_expires_in_seconds: int


class AuthMessageResponse(BaseModel):
    message: str


class AuthProvidersResponse(BaseModel):
    google_enabled: bool
    google_client_id: str | None = None


class OnboardingCourseInput(BaseModel):
    code: str = Field(..., min_length=2, max_length=32)
    name: str = Field(..., min_length=1, max_length=200)
    credits: float = Field(..., ge=0.0, le=20.0)


class OnboardingStep1(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    college: str = Field(..., min_length=2, max_length=200)
    year_of_study: str = Field(..., min_length=1, max_length=80)


class OnboardingStep2(BaseModel):
    semester: int = Field(default=6, ge=1, le=16)
    courses: list[OnboardingCourseInput] = Field(..., min_length=1, max_length=16)
    grading_scale: list[GradingBand] = Field(default_factory=list)


class OnboardingStep3(BaseModel):
    completed_credits: float = Field(..., gt=0.0, le=300.0)
    current_cgpa: float = Field(..., ge=0.0, le=10.0)
    target_cgpa: float = Field(..., ge=0.0, le=10.0)


class OnboardingStep4(BaseModel):
    target_companies: list[str] = Field(default_factory=list)
    target_role: str = Field(..., min_length=2, max_length=150)
    placement_month: str = Field(..., min_length=3, max_length=40)
    weekly_free_hours: float = Field(..., gt=0.5, le=100.0)
    best_study_time: Literal["morning", "afternoon", "evening", "night"] = "morning"


class OnboardingProgressRead(BaseModel):
    current_step: int
    completed_steps: list[int]
    step1: dict[str, object]
    step2: dict[str, object]
    step3: dict[str, object]
    step4: dict[str, object]
    is_completed: bool
    updated_at: str


class OnboardingFinishResponse(BaseModel):
    user: UserRead
    onboarding: OnboardingProgressRead
    generated_tasks_count: int
    first_day_plan_summary: str
