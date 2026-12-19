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
    carried_over: bool = False
    carried_over_from: str | None = None
    checkin_reason: str = ""
    completed_at: str | None
    created_at: str
    updated_at: str
    spawned_next_task_id: int | None = None


class BrainDumpParseRequest(BaseModel):
    text: str = Field(default="", max_length=8000)
    default_due_date: date | None = None


class BrainDumpItemDraft(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    course_category: str = Field(default="general", min_length=1, max_length=80)
    estimated_minutes: int = Field(default=30, ge=5, le=600)
    due_date: date
    priority: TaskPriority = "medium"


class BrainDumpParseResponse(BaseModel):
    items: list[BrainDumpItemDraft] = Field(default_factory=list)
    needs_clarification: bool = False
    clarification_question: str | None = None
    source: Literal["llm", "llm_repaired", "fallback", "clarify"] = "fallback"
    duplicates_removed: int = 0
    category_suggestions: list[str] = Field(default_factory=list)


class BrainDumpConfirmRequest(BaseModel):
    items: list[BrainDumpItemDraft] = Field(..., min_length=1, max_length=60)


class BrainDumpConfirmResponse(BaseModel):
    created: list[TaskRead]
    count: int


class TodayChecklistRead(BaseModel):
    date: str
    tasks: list[TaskRead]
    total_count: int
    done_count: int
    remaining_titles: list[str]
    all_done: bool
