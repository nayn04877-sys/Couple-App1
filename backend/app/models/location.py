from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDMixin


class LocationConsent(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "location_consents"
    __table_args__ = (UniqueConstraint("user_id", name="uq_location_consent_user"),)

    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    granted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retention_days: Mapped[int] = mapped_column(Integer, default=7, nullable=False)


class LocationShare(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "location_shares"
    __table_args__ = (UniqueConstraint("user_id", "scope", "target_id", name="uq_location_share_target"),)

    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    scope: Mapped[str] = mapped_column(String(16), nullable=False)  # couple | family
    target_id: Mapped[str] = mapped_column(String(36), nullable=False)  # couple_id or family_id
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LocationRecord(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "location_records"
    __table_args__ = (Index("ix_location_user_time", "user_id", "recorded_at"),)

    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    device_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("devices.id", ondelete="SET NULL"))
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    accuracy_m: Mapped[float | None] = mapped_column(Float)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
