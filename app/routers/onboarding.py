"""Resumable 4-step onboarding router (protected by auth + CSRF)."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Request

from app.config import Settings, get_settings
from app.db import get_db
from app.routers.auth import get_current_user
from app.schemas.auth import (
    OnboardingFinishResponse,
    OnboardingProgressRead,
    OnboardingStep1,
    OnboardingStep2,
    OnboardingStep3,
    OnboardingStep4,
)
from app.services import auth_service, onboarding_service

router = APIRouter(prefix="/onboarding", tags=["onboarding"])


@router.get("", response_model=OnboardingProgressRead)
def get_onboarding(
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
) -> OnboardingProgressRead:
    return onboarding_service.get_onboarding_progress(db, int(user["id"]))


@router.put("/step/1", response_model=OnboardingProgressRead)
def save_step_1(
    payload: OnboardingStep1,
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OnboardingProgressRead:
    auth_service.require_csrf(request, settings)
    return onboarding_service.save_step(db, int(user["id"]), 1, payload)


@router.put("/step/2", response_model=OnboardingProgressRead)
def save_step_2(
    payload: OnboardingStep2,
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OnboardingProgressRead:
    auth_service.require_csrf(request, settings)
    return onboarding_service.save_step(db, int(user["id"]), 2, payload)


@router.put("/step/3", response_model=OnboardingProgressRead)
def save_step_3(
    payload: OnboardingStep3,
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OnboardingProgressRead:
    auth_service.require_csrf(request, settings)
    return onboarding_service.save_step(db, int(user["id"]), 3, payload)


@router.put("/step/4", response_model=OnboardingProgressRead)
def save_step_4(
    payload: OnboardingStep4,
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OnboardingProgressRead:
    auth_service.require_csrf(request, settings)
    return onboarding_service.save_step(db, int(user["id"]), 4, payload)


@router.post("/finish", response_model=OnboardingFinishResponse)
def finish_onboarding(
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OnboardingFinishResponse:
    auth_service.require_csrf(request, settings)
    return onboarding_service.finish_onboarding(db, int(user["id"]))
