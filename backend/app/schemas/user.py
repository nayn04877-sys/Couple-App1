from __future__ import annotations

from datetime import datetime
from typing import Any, Dict

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class UserProfileOut(ORMModel):
    bio: str | None = None
    phone: str | None = None
    country: str | None = None
    timezone: str | None = None


class UserOut(ORMModel):
    id: str
    public_id: str
    email: str
    username: str
    full_name: str | None = None
    avatar_url: str | None = None
    role: str
    status: str
    email_verified: bool
    created_at: datetime
    last_login_at: datetime | None = None


class UserDetail(UserOut):
    profile: UserProfileOut | None = None


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    avatar_url: str | None = Field(default=None, max_length=512)
    bio: str | None = Field(default=None, max_length=500)
    phone: str | None = Field(default=None, max_length=32)
    country: str | None = Field(default=None, max_length=64)
    timezone: str | None = Field(default=None, max_length=64)


class SessionOut(ORMModel):
    id: str
    device_name: str | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    created_at: datetime
    last_seen_at: datetime | None = None
    revoked_at: datetime | None = None


class NotificationPrefs(BaseModel):
    connection_requests: bool = True
    connection_accepted: bool = True
    low_battery: bool = True
    charging: bool = True
    device_online: bool = True
    device_offline: bool = True
    anniversary: bool = True
    payment_updates: bool = True
    vip_expiry: bool = True
    security_alerts: bool = True
    family_activity: bool = True


class PrivacyPrefs(BaseModel):
    share_battery: bool = True
    share_app_usage: bool = True
    share_location: bool = False
    show_online_status: bool = True


class PreferencesUpdate(BaseModel):
    notifications: Dict[str, Any] | None = None
    privacy: Dict[str, Any] | None = None


class PreferencesOut(BaseModel):
    notifications: Dict[str, Any]
    privacy: Dict[str, Any]
