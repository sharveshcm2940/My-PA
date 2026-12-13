"""Task management schemas."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

TaskPriority = Literal["low", "medium", "high", "urgent"]
TaskStatus = Literal["pending", "in_progress", "completed", "missed", "cancelled"]
TaskRecurrence = Literal["none", "daily", "weekly", "monthly"]


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    course_category: str = Field(default="general", min_length=1, max_length=80)
    due_date: date | None = None
    priority: TaskPriority = "medium"
    estimated_minutes: int | None = Field(default=None, gt=0, le=600)
    marks_weightage: float | None = Field(default=None, ge=0.0, le=100.0)
    status: TaskStatus = "pending"
    recurrence: TaskRecurrence = "none"
    notes: str = Field(default="", max_length=2000)


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    course_category: str | None = Field(default=None, min_length=1, max_length=80)
    due_date: date | None = None
    priority: TaskPriority | None = None
    estimated_minutes: int | None = Field(default=None, gt=0, le=600)
    marks_weightage: float | None = Field(default=None, ge=0.0, le=100.0)
    status: TaskStatus | None = None
    recurrence: TaskRecurrence | None = None
    notes: str | None = Field(default=None, max_length=2000)


class TaskRead(BaseModel):
    id: int
    title: str
    course_category: str
    due_date: str | None
    priority: TaskPriority
    estimated_minutes: int
    marks_weightage: float | None = None
    status: TaskStatus
    recurrence: TaskRecurrence
    notes: str
    slip_count: int = 0
    last_slipped_at: str | None = None
    completed_at: str | None
    created_at: str
    updated_at: str
    spawned_next_task_id: int | None = None
