from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import CONN_PENDING
from app.database.base import Base, TimestampMixin, UUIDMixin


class CoupleInvite(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "couple_invites"

    code: Mapped[str] = mapped_column(String(12), unique=True, index=True, nullable=False)
    inviter_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class CoupleConnection(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "couple_connections"
    __table_args__ = (UniqueConstraint("requester_id", "partner_id", name="uq_couple_pair"),)

    requester_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    partner_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=CONN_PENDING, index=True, nullable=False)
    anniversary_date: Mapped[date | None] = mapped_column(Date)
    shared_note: Mapped[str | None] = mapped_column(Text)
    privacy_level: Mapped[str] = mapped_column(String(16), default="standard", nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    disconnected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    disconnected_by: Mapped[str | None] = mapped_column(String(36))
