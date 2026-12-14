"""Web Push subscription and notification scheduling schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

NotificationType = Literal["morning_plan", "task_due_1h", "evening_checkin", "exam_3_days"]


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
    status: Literal["sent", "skipped_quiet_hours", "failed"]
    created_at: str
