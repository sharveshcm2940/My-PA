"""Web Push subscription, 7 AM / 10 PM routine settings, in-app centre, and evening action router."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime

from fastapi import APIRouter, Depends, Query, Request, Response, status

from app.config import Settings, get_settings
from app.db import get_db
from app.routers.auth import get_current_user
from app.schemas.auth import AuthMessageResponse
from app.schemas.notifications import (
    DailyRoutineItemCreate,
    DailyRoutineItemRead,
    DailyRoutineItemUpdate,
    DailyRoutineToggleRequest,
    DevTriggerRequest,
    EveningRoutineActionRequest,
    EveningRoutineActionResponse,
    InAppNotificationCenterRead,
    NotificationDeliveryRead,
    PushStatusRead,
    PushSubscriptionRequest,
    PushUnsubscribeRequest,
    RoutineSettingsRead,
    RoutineSettingsUpdate,
    TodayRoutineSummaryRead,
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


@router.get("/routine", response_model=RoutineSettingsRead)
def read_routine_settings(
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RoutineSettingsRead:
    return notification_service.get_routine_settings(db, int(user["id"]), settings)


@router.put("/routine", response_model=RoutineSettingsRead)
def save_routine_settings(
    payload: RoutineSettingsUpdate,
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RoutineSettingsRead:
    auth_service.require_csrf(request, settings)
    return notification_service.update_routine_settings(db, int(user["id"]), payload, settings)


@router.get("/routine/items", response_model=TodayRoutineSummaryRead)
def list_routine_items(
    include_inactive: bool = Query(default=True),
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TodayRoutineSummaryRead:
    return notification_service.list_daily_routine(
        db,
        user_id=int(user["id"]),
        settings=settings,
        include_inactive=include_inactive,
    )


@router.post("/routine/items", response_model=DailyRoutineItemRead, status_code=status.HTTP_201_CREATED)
def create_routine_item(
    payload: DailyRoutineItemCreate,
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DailyRoutineItemRead:
    auth_service.require_csrf(request, settings)
    return notification_service.create_daily_routine_item(
        db, user_id=int(user["id"]), payload=payload, settings=settings
    )


@router.post("/routine/items/starter", response_model=TodayRoutineSummaryRead)
def load_starter_routine_items(
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TodayRoutineSummaryRead:
    auth_service.require_csrf(request, settings)
    return notification_service.load_starter_daily_routine(
        db, user_id=int(user["id"]), settings=settings
    )


@router.patch("/routine/items/{item_id}", response_model=DailyRoutineItemRead)
def update_routine_item(
    item_id: int,
    payload: DailyRoutineItemUpdate,
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DailyRoutineItemRead:
    auth_service.require_csrf(request, settings)
    return notification_service.update_daily_routine_item(
        db, user_id=int(user["id"]), item_id=item_id, payload=payload, settings=settings
    )


@router.delete("/routine/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_routine_item(
    item_id: int,
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    auth_service.require_csrf(request, settings)
    notification_service.delete_daily_routine_item(db, user_id=int(user["id"]), item_id=item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/routine/today", response_model=TodayRoutineSummaryRead)
def get_today_routine(
    today_date: date | None = Query(default=None),
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TodayRoutineSummaryRead:
    return notification_service.list_daily_routine(
        db,
        user_id=int(user["id"]),
        settings=settings,
        today_date=today_date,
        include_inactive=False,
    )


@router.post("/routine/today/{item_id}/toggle", response_model=TodayRoutineSummaryRead)
def toggle_today_routine(
    item_id: int,
    payload: DailyRoutineToggleRequest,
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TodayRoutineSummaryRead:
    auth_service.require_csrf(request, settings)
    return notification_service.toggle_daily_routine_log(
        db, user_id=int(user["id"]), item_id=item_id, payload=payload, settings=settings
    )


@router.get("/in-app", response_model=InAppNotificationCenterRead)
def read_in_app_notifications(
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> InAppNotificationCenterRead:
    return notification_service.get_in_app_notification_center(
        db, user_id=int(user["id"]), settings=settings
    )


@router.post("/in-app/seen", response_model=AuthMessageResponse)
def mark_in_app_seen(
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMessageResponse:
    auth_service.require_csrf(request, settings)
    updated = notification_service.mark_notifications_seen(db, user_id=int(user["id"]))
    return AuthMessageResponse(message=f"Marked {updated} notification(s) seen.")


@router.post("/in-app/{notification_id}/dismiss", response_model=AuthMessageResponse)
def dismiss_in_app_card(
    notification_id: int,
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMessageResponse:
    auth_service.require_csrf(request, settings)
    notification_service.dismiss_notification(
        db, user_id=int(user["id"]), notification_id=notification_id
    )
    return AuthMessageResponse(message="Dismissed.")


@router.post("/routine/evening-response", response_model=EveningRoutineActionResponse)
def submit_evening_routine_response(
    payload: EveningRoutineActionRequest,
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EveningRoutineActionResponse:
    auth_service.require_csrf(request, settings)
    return notification_service.handle_evening_routine_action(
        db, user_id=int(user["id"]), payload=payload, settings=settings
    )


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


@router.post("/dev-trigger", response_model=list[NotificationDeliveryRead])
def dev_trigger_routine(
    payload: DevTriggerRequest,
    request: Request,
    user: sqlite3.Row = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[NotificationDeliveryRead]:
    auth_service.require_csrf(request, settings)
    uid = int(user["id"])
    routine = notification_service.get_routine_settings(db, uid, settings)
    tz = scheduler_service.get_tz(routine.routine_timezone)
    now_local = datetime.now(tz)
    if payload.routine_date:
        target = date.fromisoformat(payload.routine_date[:10])
        now_local = now_local.replace(year=target.year, month=target.month, day=target.day)

    kinds = {"morning", "evening"} if payload.kind == "both" else {payload.kind}
    return notification_service.evaluate_and_send_for_user(
        db,
        user_id=uid,
        now_local=now_local,
        settings=settings,
        force_kinds=kinds if payload.force else None,
    )
