from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class PaymentOut(ORMModel):
    id: str
    user_id: str
    plan_code: str
    days: int
    amount_cents: int
    currency: str
    method: str
    transaction_ref: str
    status: str
    receipt_mime: str | None = None
    receipt_size: int | None = None
    admin_notes: str | None = None
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    vip_starts_at: datetime | None = None
    vip_expires_at: datetime | None = None
    created_at: datetime
    user_email: str | None = None
    user_username: str | None = None


class PaymentAdminOut(PaymentOut):
    receipt_available: bool = False


class ApprovePaymentRequest(BaseModel):
    days: int | None = Field(default=None, gt=0, le=3650)
    admin_notes: str | None = Field(default=None, max_length=500)


class RejectPaymentRequest(BaseModel):
    admin_notes: str = Field(min_length=3, max_length=500)


class PaymentInstructions(BaseModel):
    currency: str
    instructions: str
    plans: list


class ActivationCodeOut(ORMModel):
    id: str
    code: str
    days: int
    active: bool
    used_by: str | None = None
    used_at: datetime | None = None
    expires_at: datetime | None = None
    created_at: datetime


class ActivationCodeCreate(BaseModel):
    days: int = Field(gt=0, le=3650)
    count: int = Field(default=1, ge=1, le=50)
    expires_in_days: int | None = Field(default=None, gt=0, le=365)
