"""Settings router: profile, theme & quiet-hours preferences, JSON data export, and account deletion."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Request, Response

from app.config import Settings, get_settings
from app.db import get_db
from app.routers.auth import _clear_auth_cookies, get_current_user
from app.schemas.auth import AuthMessageResponse
from app.schemas.settings import DeleteAccountRequest, SettingsBundleRead, SettingsUpdateRequest
from app.services import auth_service, settings_service

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=SettingsBundleRead)
def get_user_settings(
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
) -> SettingsBundleRead:
    return settings_service.get_settings_bundle(db, user)


@router.patch("", response_model=SettingsBundleRead)
def update_user_settings(
    payload: SettingsUpdateRequest,
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SettingsBundleRead:
    auth_service.require_csrf(request, settings)
    return settings_service.update_settings_bundle(db, user, payload)


@router.get("/export")
def export_notebook_data(
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
) -> dict[str, object]:
    return settings_service.export_user_notebook(db, user)


@router.delete("/account", response_model=AuthMessageResponse)
def delete_account(
    payload: DeleteAccountRequest,
    request: Request,
    response: Response,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMessageResponse:
    auth_service.require_csrf(request, settings)
    settings_service.delete_user_account(db, user, payload)
    _clear_auth_cookies(response)
    return AuthMessageResponse(message="Account deleted.")
