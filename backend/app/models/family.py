from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDMixin


class FamilyGroup(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "family_groups"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    owner_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    invite_code: Mapped[str] = mapped_column(String(12), unique=True, index=True, nullable=False)
    anniversary_date: Mapped[date | None] = mapped_column(Date)
    description: Mapped[str | None] = mapped_column(Text)


class FamilyMember(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "family_members"
    __table_args__ = (UniqueConstraint("family_id", "user_id", name="uq_family_member"),)

    family_id: Mapped[str] = mapped_column(String(36), ForeignKey("family_groups.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(16), default="member", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    joined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FamilyEvent(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "family_events"

    family_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("family_groups.id", ondelete="CASCADE"), index=True)
    couple_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("couple_connections.id", ondelete="CASCADE"), index=True)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
