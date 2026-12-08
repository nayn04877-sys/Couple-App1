from __future__ import annotations

from datetime import date, datetime
from typing import List

from pydantic import BaseModel


class ReportSummary(BaseModel):
    period: str
    start: date
    end: date
    screen_time_seconds: int
    daily_screen_time: List[dict]
    top_apps: List[dict]
    battery_average: float | None = None
    battery_min: int | None = None
    battery_low_events: int
    device_online_minutes: int
    monitoring_points: int
    generated_at: datetime
    limited: bool = False
