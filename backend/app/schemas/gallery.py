from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import ORMModel


class PhotoOut(ORMModel):
    id: str
    owner_id: str
    couple_id: str | None = None
    family_id: str | None = None
    album: str
    original_name: str
    mime_type: str
    size_bytes: int
    caption: str | None = None
    created_at: datetime


class GalleryUsage(BaseModel):
    photo_count: int
    storage_bytes: int
    storage_limit_bytes: int
    photo_limit: int


class NoteCreate(BaseModel):
    title: str
    body: str = ""
    couple_id: str | None = None
    family_id: str | None = None
    pinned: bool = False


class NoteOut(ORMModel):
    id: str
    owner_id: str
    couple_id: str | None = None
    family_id: str | None = None
    title: str
    body: str
    pinned: bool
    created_at: datetime
    updated_at: datetime
