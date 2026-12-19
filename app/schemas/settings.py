"""User settings, notification quiet hours, data export, and account deletion schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.auth import UserRead

ThemePreference = Literal["light"]
BestStudyTime = Literal["morning", "afternoon", "evening", "night"]


class SettingsPreferencesRead(BaseModel):
    theme: ThemePreference = "light"
    notifications_enabled: bool = True
    morning_plan_notify: bool = True
    evening_checkin_notify: bool = True
    exam_reminder_notify: bool = True
    quiet_hours_start: str = "22:30"
    quiet_hours_end: str = "07:00"
    routine_timezone: str = "Asia/Kolkata"
    morning_plan_time: str = "07:00"
    evening_checkin_time: str = "22:00"
    updated_at: str


class SettingsBundleRead(BaseModel):
    user: UserRead
    preferences: SettingsPreferencesRead


class SettingsUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    college: str | None = Field(default=None, max_length=200)
    year_of_study: str | None = Field(default=None, max_length=80)
    current_cgpa: float | None = Field(default=None, ge=0.0, le=10.0)
    target_cgpa: float | None = Field(default=None, ge=0.0, le=10.0)
    weekly_free_hours: float | None = Field(default=None, gt=0.5, le=100.0)
    best_study_time: BestStudyTime | None = None
    theme: ThemePreference | None = None
    notifications_enabled: bool | None = None
    morning_plan_notify: bool | None = None
    evening_checkin_notify: bool | None = None
    exam_reminder_notify: bool | None = None
    quiet_hours_start: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    quiet_hours_end: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    routine_timezone: str | None = Field(default=None, min_length=1, max_length=64)
    morning_plan_time: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    evening_checkin_time: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")


class DeleteAccountRequest(BaseModel):
    confirm_email: str = Field(..., min_length=3, max_length=200)
    password: str = Field(default="", max_length=128)
