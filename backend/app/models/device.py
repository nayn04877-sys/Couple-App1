from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDMixin


class Device(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "devices"
    __table_args__ = (UniqueConstraint("user_id", "hardware_id", name="uq_device_user_hardware"),)

    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    hardware_id: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str | None] = mapped_column(String(120))
    brand: Mapped[str | None] = mapped_column(String(64))
    model: Mapped[str | None] = mapped_column(String(64))
    android_version: Mapped[str | None] = mapped_column(String(32))
    sdk_int: Mapped[int | None] = mapped_column(Integer)
    app_version: Mapped[str | None] = mapped_column(String(32))
    battery_percent: Mapped[int | None] = mapped_column(Integer)
    charging: Mapped[bool | None] = mapped_column(Boolean)
    battery_temp_c: Mapped[float | None] = mapped_column(Float)
    network_type: Mapped[str | None] = mapped_column(String(32))
    wifi_connected: Mapped[bool | None] = mapped_column(Boolean)
    storage_free_bytes: Mapped[int | None] = mapped_column(BigInteger)
    storage_total_bytes: Mapped[int | None] = mapped_column(BigInteger)
    ram_total_bytes: Mapped[int | None] = mapped_column(BigInteger)
    ram_available_bytes: Mapped[int | None] = mapped_column(BigInteger)
    uptime_seconds: Mapped[int | None] = mapped_column(BigInteger)
    online: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    fcm_token: Mapped[str | None] = mapped_column(String(255))
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class DeviceConnection(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "device_connections"
    __table_args__ = (UniqueConstraint("device_id", "viewer_id", name="uq_device_viewer"),)

    device_id: Mapped[str] = mapped_column(String(36), ForeignKey("devices.id", ondelete="CASCADE"), index=True, nullable=False)
    owner_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    viewer_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    scope: Mapped[str] = mapped_column(String(16), default="couple", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)


class MonitoringRecord(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "monitoring_records"
    __table_args__ = (Index("ix_monitoring_device_time", "device_id", "recorded_at"),)

    device_id: Mapped[str] = mapped_column(String(36), ForeignKey("devices.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    battery_percent: Mapped[int | None] = mapped_column(Integer)
    charging: Mapped[bool | None] = mapped_column(Boolean)
    battery_temp_c: Mapped[float | None] = mapped_column(Float)
    network_type: Mapped[str | None] = mapped_column(String(32))
    wifi_connected: Mapped[bool | None] = mapped_column(Boolean)
    storage_free_bytes: Mapped[int | None] = mapped_column(BigInteger)
    ram_available_bytes: Mapped[int | None] = mapped_column(BigInteger)
    uptime_seconds: Mapped[int | None] = mapped_column(BigInteger)
    online: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)


class AppUsageRecord(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "app_usage_records"
    __table_args__ = (
        UniqueConstraint("device_id", "package_name", "usage_date", name="uq_usage_device_pkg_day"),
        Index("ix_usage_device_date", "device_id", "usage_date"),
    )

    device_id: Mapped[str] = mapped_column(String(36), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    package_name: Mapped[str] = mapped_column(String(255), nullable=False)
    app_label: Mapped[str | None] = mapped_column(String(255))
    usage_seconds: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    usage_date: Mapped[date] = mapped_column(Date, nullable=False)
    last_time_used: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
