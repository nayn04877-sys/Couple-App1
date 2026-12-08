from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDMixin


class SharedNote(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "shared_notes"

    owner_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    couple_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("couple_connections.id", ondelete="CASCADE"), index=True)
    family_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("family_groups.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    pinned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
