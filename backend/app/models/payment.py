from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import PAYMENT_PENDING
from app.database.base import Base, TimestampMixin, UUIDMixin


class Payment(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "payments"

    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    plan_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("vip_plans.id", ondelete="SET NULL"))
    plan_code: Mapped[str] = mapped_column(String(32), nullable=False)
    days: Mapped[int] = mapped_column(Integer, nullable=False)
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="MMK", nullable=False)
    method: Mapped[str] = mapped_column(String(64), default="manual_transfer", nullable=False)
    transaction_ref: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=PAYMENT_PENDING, index=True, nullable=False)
    receipt_path: Mapped[str | None] = mapped_column(String(512))
    receipt_mime: Mapped[str | None] = mapped_column(String(64))
    receipt_size: Mapped[int | None] = mapped_column(Integer)
    admin_notes: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[str | None] = mapped_column(String(36))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    vip_starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    vip_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ActivationCode(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "activation_codes"

    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    days: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36))
    used_by: Mapped[str | None] = mapped_column(String(36))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
