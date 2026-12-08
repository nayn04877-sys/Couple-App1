from __future__ import annotations

from datetime import datetime
from typing import List

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class VipPlanOut(ORMModel):
    id: str
    code: str
    name: str
    days: int
    price_cents: int
    currency: str
    description: str | None = None
    active: bool
    sort_order: int


class MembershipOut(BaseModel):
    plan: str
    status: str
    started_at: datetime | None = None
    expires_at: datetime | None = None
    days_remaining: int = 0
    is_vip: bool = False
    features: List[str] = []
    suspended: bool = False


class MembershipEventOut(ORMModel):
    id: str
    action: str
    plan: str
    performed_by: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    notes: str | None = None
    created_at: datetime


class ActivationRequest(BaseModel):
    code: str = Field(min_length=4, max_length=64)


class GrantVipRequest(BaseModel):
    days: int = Field(gt=0, le=3650)
    notes: str | None = Field(default=None, max_length=500)
