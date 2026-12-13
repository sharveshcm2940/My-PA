"""Tasks CRUD router."""

from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, Query, Response, status

from app.db import get_db
from app.schemas.tasks import TaskCreate, TaskPriority, TaskRead, TaskStatus, TaskUpdate
from app.services import tasks_service

router = APIRouter(prefix="/tasks", tags=["tasks"])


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
