"""Web Push subscription and notification scheduling schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

NotificationType = Literal[
    "morning_plan",
    "task_due_1h",
    "evening_checkin",
    "exam_3_days",
    "carry_over",
    "all_done",
]


class PushKeysInput(BaseModel):
    p256dh: str = Field(..., min_length=10, max_length=500)
    auth: str = Field(..., min_length=8, max_length=250)


class PushSubscriptionRequest(BaseModel):
    endpoint: str = Field(..., min_length=10, max_length=2000)
    keys: PushKeysInput
    user_agent: str = Field(default="", max_length=300)


class PushUnsubscribeRequest(BaseModel):
    endpoint: str | None = Field(default=None, max_length=2000)


class PushStatusRead(BaseModel):
    vapid_enabled: bool
    subscribed: bool
    subscription_count: int


class VapidPublicKeyRead(BaseModel):
    public_key: str
    enabled: bool


class NotificationDeliveryRead(BaseModel):
    id: int
    notification_type: NotificationType
    title: str
    body: str
    status: Literal["sent", "in_app_only", "skipped_quiet_hours", "failed"]
    action_url: str = "/today"
    payload: dict[str, Any] = Field(default_factory=dict)
    seen_at: str | None = None
    dismissed_at: str | None = None
    created_at: str


class RoutineSettingsRead(BaseModel):
    morning_plan_time: str = "07:00"
    evening_checkin_time: str = "22:00"
    routine_timezone: str = "Asia/Kolkata"
    notifications_enabled: bool = True
    morning_plan_notify: bool = True
    evening_checkin_notify: bool = True
    exam_reminder_notify: bool = True
    quiet_hours_start: str = "22:30"
    quiet_hours_end: str = "07:00"


class RoutineSettingsUpdate(BaseModel):
    morning_plan_time: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    evening_checkin_time: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    routine_timezone: str | None = Field(default=None, min_length=1, max_length=64)
    notifications_enabled: bool | None = None
    morning_plan_notify: bool | None = None
    evening_checkin_notify: bool | None = None
    exam_reminder_notify: bool | None = None
    quiet_hours_start: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    quiet_hours_end: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")


class RoutineActionButton(BaseModel):
    action: str
    title: str


class EveningRoutineTaskRef(BaseModel):
    id: int
    title: str
    course_category: str
    estimated_minutes: int
    due_date: str | None = None
    carried_over: bool = False


class RoutineHabitRef(BaseModel):
    id: int
    title: str
    time_slot: str
    duration_minutes: int
    category: str
    status: Literal["pending", "followed", "skipped"] = "pending"


class InAppRoutineCard(BaseModel):
    notification_id: int
    kind: Literal["morning_plan", "evening_checkin", "all_done"]
    title: str
    body: str
    actions: list[RoutineActionButton] = Field(default_factory=list)
    items: list[EveningRoutineTaskRef] = Field(default_factory=list)
    routine_items: list[RoutineHabitRef] = Field(default_factory=list)
    is_empty: bool = False
    all_done: bool = False
    total_today_count: int = 0
    done_today_count: int = 0
    created_at: str


class InAppNotificationCenterRead(BaseModel):
    routine_date: str
    timezone: str
    morning_plan_time: str
    evening_checkin_time: str
    unseen_count: int
    morning_card: InAppRoutineCard | None = None
    evening_card: InAppRoutineCard | None = None
    feed: list[NotificationDeliveryRead] = Field(default_factory=list)


EveningRoutineMode = Literal["all_done", "some_done", "not_yet"]


class EveningRoutineActionRequest(BaseModel):
    mode: EveningRoutineMode
    completed_task_ids: list[int] = Field(default_factory=list)
    followed_routine_ids: list[int] = Field(default_factory=list)
    reason: str = Field(default="", max_length=200)
    custom_note: str = Field(default="", max_length=500)
    routine_date: str | None = None


class EveningRoutineActionResponse(BaseModel):
    mode: EveningRoutineMode
    completed_count: int
    followed_routine_count: int = 0
    carried_over_count: int
    carried_over_titles: list[str] = Field(default_factory=list)
    message: str
    next_due_date: str


RoutineItemStatus = Literal["pending", "followed", "skipped"]


class DailyRoutineItemCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=180)
    time_slot: str = Field(default="07:30", pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    duration_minutes: int = Field(default=30, ge=5, le=600)
    category: str = Field(default="study", min_length=1, max_length=60)
    is_active: bool = True


class DailyRoutineItemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=180)
    time_slot: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    duration_minutes: int | None = Field(default=None, ge=5, le=600)
    category: str | None = Field(default=None, min_length=1, max_length=60)
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=1000)


class RoutineDayDot(BaseModel):
    date: str
    label: str
    status: RoutineItemStatus


class DailyRoutineItemRead(BaseModel):
    id: int
    title: str
    time_slot: str
    duration_minutes: int
    category: str
    is_active: bool
    sort_order: int
    today_status: RoutineItemStatus = "pending"
    today_reason: str = ""
    weekly_followed: int = 0
    last_7_days: list[RoutineDayDot] = Field(default_factory=list)
    created_at: str
    updated_at: str


class DailyRoutineToggleRequest(BaseModel):
    status: RoutineItemStatus
    reason: str = Field(default="", max_length=200)
    log_date: str | None = None


class TodayRoutineSummaryRead(BaseModel):
    date: str
    total_count: int
    followed_count: int
    skipped_count: int
    pending_count: int
    adherence_percent: int
    items: list[DailyRoutineItemRead] = Field(default_factory=list)


class DevTriggerRequest(BaseModel):
    kind: Literal["morning", "evening", "both"] = "both"
    force: bool = True
    routine_date: str | None = None
