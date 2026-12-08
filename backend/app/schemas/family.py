from __future__ import annotations

from datetime import date, datetime
from typing import List

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class FamilyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    anniversary_date: date | None = None


class FamilyJoin(BaseModel):
    code: str = Field(min_length=4, max_length=12)


class FamilyMemberOut(BaseModel):
    id: str
    user_id: str
    username: str
    public_id: str
    role: str
    status: str
    joined_at: datetime | None = None


class FamilyOut(BaseModel):
    id: str
    name: str
    description: str | None = None
    invite_code: str
    owner_id: str
    anniversary_date: date | None = None
    created_at: datetime
    members: List[FamilyMemberOut] = []
    my_role: str | None = None


class FamilyEventCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    event_date: date
    note: str | None = Field(default=None, max_length=1000)


class FamilyEventOut(ORMModel):
    id: str
    family_id: str | None = None
    couple_id: str | None = None
    title: str
    event_date: date
    note: str | None = None
    created_by: str
    created_at: datetime


class FamilyRoleUpdate(BaseModel):
    role: str = Field(pattern="^(admin|member)$")
