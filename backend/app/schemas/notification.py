from __future__ import annotations

from datetime import datetime

from app.schemas.common import ORMModel


class NotificationOut(ORMModel):
    id: str
    type: str
    title: str
    body: str
    data: str | None = None
    read: bool
    created_at: datetime
