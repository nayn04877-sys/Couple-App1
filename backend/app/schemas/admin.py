from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class AdminUserOut(BaseModel):
    id: str
    public_id: str
    email: str
    username: str
    full_name: str | None = None
    role: str
    status: str
    email_verified: bool
    created_at: datetime
    last_login_at: datetime | None = None
    plan: str = "free"
    membership_status: str = "none"
    vip_expires_at: datetime | None = None


class AdminUserDetail(AdminUserOut):
    device_count: int = 0
    photo_count: int = 0
    payment_count: int = 0
    membership_history: List[dict] = []


class AdminActionRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class AdminLogOut(ORMModel):
    id: str
    admin_id: str
    action: str
    target_user_id: str | None = None
    detail: str | None = None
    ip_address: str | None = None
    created_at: datetime


class AdminStats(BaseModel):
    total_users: int
    active_users: int
    suspended_users: int
    banned_users: int
    vip_users: int
    free_users: int
    pending_payments: int
    revenue_cents: int
    devices_online: int
    photos: int
    memberships_expiring_7d: int
    generated_at: datetime


class SettingUpdate(BaseModel):
    value: str = Field(max_length=2000)


class OnlineDevice(BaseModel):
    id: str
    user_id: str
    username: str
    model: str | None = None
    battery_percent: int | None = None
    charging: bool | None = None
    last_sync_at: datetime | None = None
    online: bool


class PlanUpdate(BaseModel):
    name: Optional[str] = None
    days: Optional[int] = Field(default=None, gt=0, le=3650)
    price_cents: Optional[int] = Field(default=None, ge=0)
    currency: Optional[str] = None
    description: Optional[str] = None
    active: Optional[bool] = None


class SettingsMap(BaseModel):
    values: Dict[str, str]
