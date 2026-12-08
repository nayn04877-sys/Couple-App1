from __future__ import annotations

from datetime import date, datetime
from typing import List

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class DeviceRegister(BaseModel):
    hardware_id: str = Field(min_length=4, max_length=128)
    name: str | None = Field(default=None, max_length=120)
    brand: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=64)
    android_version: str | None = Field(default=None, max_length=32)
    sdk_int: int | None = Field(default=None, ge=19, le=99)
    app_version: str | None = Field(default=None, max_length=32)
    fcm_token: str | None = Field(default=None, max_length=255)


class DeviceSync(BaseModel):
    hardware_id: str = Field(min_length=4, max_length=128)
    battery_percent: int | None = Field(default=None, ge=0, le=100)
    charging: bool | None = None
    battery_temp_c: float | None = Field(default=None, ge=-30, le=120)
    network_type: str | None = Field(default=None, max_length=32)
    wifi_connected: bool | None = None
    storage_free_bytes: int | None = Field(default=None, ge=0)
    storage_total_bytes: int | None = Field(default=None, ge=0)
    ram_total_bytes: int | None = Field(default=None, ge=0)
    ram_available_bytes: int | None = Field(default=None, ge=0)
    uptime_seconds: int | None = Field(default=None, ge=0)
    online: bool = True
    app_version: str | None = Field(default=None, max_length=32)


class DeviceOut(ORMModel):
    id: str
    name: str | None = None
    brand: str | None = None
    model: str | None = None
    android_version: str | None = None
    sdk_int: int | None = None
    app_version: str | None = None
    battery_percent: int | None = None
    charging: bool | None = None
    battery_temp_c: float | None = None
    network_type: str | None = None
    wifi_connected: bool | None = None
    storage_free_bytes: int | None = None
    storage_total_bytes: int | None = None
    ram_total_bytes: int | None = None
    ram_available_bytes: int | None = None
    uptime_seconds: int | None = None
    online: bool
    last_sync_at: datetime | None = None
    owner_id: str | None = None
    owner_username: str | None = None
    created_at: datetime


class MonitoringPoint(ORMModel):
    id: str
    battery_percent: int | None = None
    charging: bool | None = None
    battery_temp_c: float | None = None
    network_type: str | None = None
    wifi_connected: bool | None = None
    storage_free_bytes: int | None = None
    ram_available_bytes: int | None = None
    uptime_seconds: int | None = None
    online: bool
    recorded_at: datetime


class SyncResult(BaseModel):
    server_time: datetime
    device: DeviceOut
    record_id: str
    history_days: int
    pending_notifications: int


class AppUsageIn(BaseModel):
    package_name: str = Field(min_length=1, max_length=255)
    app_label: str | None = Field(default=None, max_length=255)
    usage_seconds: int = Field(ge=0, le=86400)
    usage_date: date
    last_time_used: datetime | None = None


class AppUsageBatch(BaseModel):
    hardware_id: str = Field(min_length=4, max_length=128)
    entries: List[AppUsageIn] = Field(min_length=1, max_length=200)


class AppUsageOut(ORMModel):
    package_name: str
    app_label: str | None = None
    usage_seconds: int
    usage_date: date


class UsageSummary(BaseModel):
    days: int
    total_seconds: int
    daily_average_seconds: int
    top_apps: List[AppUsageOut]
    daily_totals: List[dict]
    detailed: bool
    timeline: List[AppUsageOut] = []


class ConsentUpdate(BaseModel):
    scope: str = Field(pattern="^(monitoring|usage_stats|location|notifications)$")
    granted: bool
    note: str | None = Field(default=None, max_length=255)
