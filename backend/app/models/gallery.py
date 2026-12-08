from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDMixin


class SharedPhoto(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "shared_photos"

    owner_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    couple_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("couple_connections.id", ondelete="CASCADE"), index=True)
    family_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("family_groups.id", ondelete="CASCADE"), index=True)
    album: Mapped[str] = mapped_column(String(80), default="Shared", nullable=False)
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    caption: Mapped[str | None] = mapped_column(Text)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
