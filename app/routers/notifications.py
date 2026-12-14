"""Web Push subscription and delivery inspection router."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from fastapi import APIRouter, Depends, Request

from app.config import Settings, get_settings
from app.db import get_db
from app.routers.auth import get_current_user
from app.schemas.auth import AuthMessageResponse
from app.schemas.notifications import (
    NotificationDeliveryRead,
    PushStatusRead,
    PushSubscriptionRequest,
    PushUnsubscribeRequest,
    VapidPublicKeyRead,
)
from app.services import auth_service, notification_service, scheduler_service

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("/vapid-public-key", response_model=VapidPublicKeyRead)
def get_vapid_public_key(settings: Settings = Depends(get_settings)) -> VapidPublicKeyRead:
    enabled = bool(settings.vapid_public_key and settings.vapid_private_key)
    return VapidPublicKeyRead(public_key=settings.vapid_public_key, enabled=enabled)


@router.get("/status", response_model=PushStatusRead)
def get_push_status(
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PushStatusRead:
    count = notification_service.get_subscription_count(db, int(user["id"]))
    return PushStatusRead(
        vapid_enabled=bool(settings.vapid_public_key and settings.vapid_private_key),
        subscribed=count > 0,
        subscription_count=count,
    )


@router.post("/subscribe", response_model=PushStatusRead)
def subscribe_push(
    payload: PushSubscriptionRequest,
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PushStatusRead:
    auth_service.require_csrf(request, settings)
    uid = int(user["id"])
    notification_service.save_subscription(db, uid, payload)
    count = notification_service.get_subscription_count(db, uid)
    return PushStatusRead(
        vapid_enabled=bool(settings.vapid_public_key and settings.vapid_private_key),
        subscribed=count > 0,
        subscription_count=count,
    )


@router.post("/unsubscribe", response_model=AuthMessageResponse)
def unsubscribe_push(
    payload: PushUnsubscribeRequest,
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMessageResponse:
    auth_service.require_csrf(request, settings)
    removed = notification_service.remove_subscription(db, int(user["id"]), payload.endpoint)
    return AuthMessageResponse(message=f"Unsubscribed ({removed} device(s) removed).")


@router.post("/evaluate", response_model=list[NotificationDeliveryRead])
def evaluate_now(
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[NotificationDeliveryRead]:
    auth_service.require_csrf(request, settings)
    now_local = datetime.now(scheduler_service.get_tz(settings.timezone))
    return notification_service.evaluate_and_send_for_user(
        db,
        user_id=int(user["id"]),
        now_local=now_local,
        settings=settings,
    )
