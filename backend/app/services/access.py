from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    CoupleConnection,
    Device,
    DeviceConnection,
    FamilyGroup,
    FamilyMember,
    User,
)


def accepted_couple(db: Session, user_id: str, other_id: str) -> CoupleConnection | None:
    return db.scalar(
        select(CoupleConnection).where(
            CoupleConnection.status == "accepted",
            (
                ((CoupleConnection.requester_id == user_id) & (CoupleConnection.partner_id == other_id))
                | ((CoupleConnection.requester_id == other_id) & (CoupleConnection.partner_id == user_id))
            ),
        )
    )


def shared_family(db: Session, user_id: str, other_id: str) -> FamilyMember | None:
    my_groups = db.scalars(
        select(FamilyMember.family_id).where(
            FamilyMember.user_id == user_id, FamilyMember.status == "active"
        )
    ).all()
    if not my_groups:
        return None
    return db.scalar(
        select(FamilyMember).where(
            FamilyMember.user_id == other_id,
            FamilyMember.status == "active",
            FamilyMember.family_id.in_(my_groups),
        )
    )


def can_view_device(db: Session, viewer: User, device: Device) -> bool:
    if viewer.id == device.user_id:
        return True
    if viewer.role == "admin":
        return True
    link = db.scalar(
        select(DeviceConnection).where(
            DeviceConnection.device_id == device.id,
            DeviceConnection.viewer_id == viewer.id,
            DeviceConnection.status == "active",
        )
    )
    if link is not None:
        return True
    return bool(accepted_couple(db, viewer.id, device.user_id) or shared_family(db, viewer.id, device.user_id))


def family_role(db: Session, family_id: str, user_id: str) -> str | None:
    member = db.scalar(
        select(FamilyMember).where(
            FamilyMember.family_id == family_id,
            FamilyMember.user_id == user_id,
            FamilyMember.status == "active",
        )
    )
    return member.role if member else None


def is_family_member(db: Session, family_id: str, user_id: str) -> bool:
    return family_role(db, family_id, user_id) is not None


def family_of(db: Session, family_id: str) -> FamilyGroup | None:
    return db.get(FamilyGroup, family_id)
