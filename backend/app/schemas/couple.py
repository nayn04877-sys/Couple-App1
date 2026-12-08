from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class CoupleInviteOut(BaseModel):
    code: str
    expires_at: datetime


class CoupleConnectRequest(BaseModel):
    code: str = Field(min_length=4, max_length=12)


class CoupleMember(BaseModel):
    id: str
    username: str
    public_id: str
    avatar_url: str | None = None
    status: str


class CoupleOut(ORMModel):
    id: str
    status: str
    anniversary_date: date | None = None
    shared_note: str | None = None
    privacy_level: str
    requester_id: str
    partner_id: str
    accepted_at: datetime | None = None
    created_at: datetime
    partner: CoupleMember | None = None
    requester: CoupleMember | None = None


class CoupleUpdate(BaseModel):
    anniversary_date: date | None = None
    shared_note: str | None = Field(default=None, max_length=2000)
    privacy_level: str | None = Field(default=None, pattern="^(standard|private|minimal)$")
