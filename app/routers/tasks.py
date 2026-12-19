"""Tasks CRUD router."""

from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, Query, Response, status

from app.config import Settings, get_settings
from app.db import get_db
from app.routers.chat import get_ollama_client
from app.schemas.tasks import (
    BrainDumpConfirmRequest,
    BrainDumpConfirmResponse,
    BrainDumpParseRequest,
    BrainDumpParseResponse,
    TaskCreate,
    TaskPriority,
    TaskRead,
    TaskStatus,
    TaskUpdate,
    TodayChecklistRead,
)
from app.services import brain_dump_service, tasks_service
from app.services.ollama_client import OllamaClient

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("/today", response_model=TodayChecklistRead)
def get_today_checklist(
    today_date: date | None = Query(default=None),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TodayChecklistRead:
    return tasks_service.list_today_checklist(
        db,
        today_date=today_date,
        timezone_name=settings.timezone,
    )


@router.post("/brain-dump/parse", response_model=BrainDumpParseResponse)
async def parse_brain_dump_endpoint(
    payload: BrainDumpParseRequest,
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
    ollama: OllamaClient = Depends(get_ollama_client),
) -> BrainDumpParseResponse:
    return await brain_dump_service.parse_brain_dump(
        db,
        payload.text,
        ollama,
        default_due_date=payload.default_due_date,
        timezone_name=settings.timezone,
    )


@router.post("/brain-dump/confirm", response_model=BrainDumpConfirmResponse, status_code=status.HTTP_201_CREATED)
def confirm_brain_dump_endpoint(
    payload: BrainDumpConfirmRequest,
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BrainDumpConfirmResponse:
    return brain_dump_service.confirm_brain_dump(
        db,
        payload,
        timezone_name=settings.timezone,
    )


@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate, db: sqlite3.Connection = Depends(get_db)) -> TaskRead:
    return tasks_service.create_task(db, payload)


@router.get("", response_model=list[TaskRead])
def list_tasks(
    status_filter: TaskStatus | None = Query(default=None, alias="status"),
    course_category: str | None = Query(default=None),
    priority: TaskPriority | None = Query(default=None),
    due_before: date | None = Query(default=None),
    db: sqlite3.Connection = Depends(get_db),
) -> list[TaskRead]:
    return tasks_service.list_tasks(
        db,
        status=status_filter,
        course_category=course_category,
        priority=priority,
        due_before=due_before,
    )


@router.get("/{task_id}", response_model=TaskRead)
def get_task(task_id: int, db: sqlite3.Connection = Depends(get_db)) -> TaskRead:
    return tasks_service.get_task(db, task_id)


@router.patch("/{task_id}", response_model=TaskRead)
def update_task(task_id: int, payload: TaskUpdate, db: sqlite3.Connection = Depends(get_db)) -> TaskRead:
    return tasks_service.update_task(db, task_id, payload)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, db: sqlite3.Connection = Depends(get_db)) -> Response:
    tasks_service.delete_task(db, task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
