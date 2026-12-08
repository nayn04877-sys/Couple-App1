from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class ConsentRequest(BaseModel):
    granted: bool
    retention_days: int = Field(default=7, ge=1, le=365)
    note: str | None = Field(default=None, max_length=255)


class ShareRequest(BaseModel):
    scope: str = Field(pattern="^(couple|family)$")
    target_id: str
    enabled: bool = True


class LocationPing(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, ge=0, le=100000)
    hardware_id: str | None = None


class LocationOut(ORMModel):
    id: str
    user_id: str
    latitude: float
    longitude: float
    accuracy_m: float | None = None
    recorded_at: datetime


class LocationState(BaseModel):
    consent_granted: bool
    retention_days: int
    shares: list
