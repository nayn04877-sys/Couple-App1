from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.constants import (
    FREE_FEATURES,
    MEMBERSHIP_ACTIVE,
    MEMBERSHIP_EXPIRED,
    MEMBERSHIP_NONE,
    MEMBERSHIP_SUSPENDED,
    PLAN_FREE,
    PLAN_VIP,
    VIP_FEATURES,
)
from app.models import Membership, MembershipEvent, User


def as_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def ensure_membership(db: Session, user: User) -> Membership:
    membership = db.scalar(select(Membership).where(Membership.user_id == user.id))
    if membership is None:
        membership = Membership(user_id=user.id, plan=PLAN_FREE, status=MEMBERSHIP_NONE)
        db.add(membership)
        db.flush()
    return membership


def refresh_status(db: Session, membership: Membership) -> Membership:
    """Expire VIP lazily; never fabricate dates."""
    if membership.plan == PLAN_VIP and membership.status == MEMBERSHIP_ACTIVE:
        expires = as_utc(membership.expires_at)
        if expires is not None and expires <= datetime.now(timezone.utc):
            membership.status = MEMBERSHIP_EXPIRED
            db.flush()
    return membership


def is_vip(db: Session, user: User) -> bool:
    membership = ensure_membership(db, user)
    refresh_status(db, membership)
    return membership.plan == PLAN_VIP and membership.status == MEMBERSHIP_ACTIVE


def membership_snapshot(db: Session, user: User) -> Tuple[Membership, bool, List[str], int]:
    membership = ensure_membership(db, user)
    refresh_status(db, membership)
    vip = membership.plan == PLAN_VIP and membership.status == MEMBERSHIP_ACTIVE
    features = VIP_FEATURES if vip else FREE_FEATURES
    days = 0
    if vip and membership.expires_at:
        delta = as_utc(membership.expires_at) - datetime.now(timezone.utc)
        days = max(0, delta.days + (1 if delta.seconds else 0))
    return membership, vip, features, days


def grant_vip(
    db: Session,
    *,
    user: User,
    days: int,
    granted_by: Optional[str],
    action: str = "grant",
    notes: Optional[str] = None,
    commit: bool = True,
) -> Membership:
    if days <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="days must be positive")
    membership = ensure_membership(db, user)
    now = datetime.now(timezone.utc)
    current_expiry = as_utc(membership.expires_at)
    if membership.plan == PLAN_VIP and membership.status == MEMBERSHIP_ACTIVE and current_expiry and current_expiry > now:
        new_expiry = current_expiry + timedelta(days=days)
        starts_at = as_utc(membership.started_at) or now
    else:
        new_expiry = now + timedelta(days=days)
        starts_at = now
    membership.plan = PLAN_VIP
    membership.status = MEMBERSHIP_ACTIVE
    membership.started_at = starts_at
    membership.expires_at = new_expiry
    membership.suspended_at = None
    membership.granted_by = granted_by
    membership.notes = notes
    db.add(membership)
    db.add(
        MembershipEvent(
            user_id=user.id,
            action=action,
            performed_by=granted_by,
            plan=PLAN_VIP,
            starts_at=starts_at,
            ends_at=new_expiry,
            notes=notes,
        )
    )
    if commit:
        db.commit()
        db.refresh(membership)
    else:
        db.flush()
    return membership


def revoke_vip(db: Session, *, user: User, admin_id: str, reason: Optional[str] = None, commit: bool = True) -> Membership:
    membership = ensure_membership(db, user)
    membership.status = MEMBERSHIP_EXPIRED
    membership.expires_at = datetime.now(timezone.utc)
    membership.plan = PLAN_VIP
    db.add(
        MembershipEvent(
            user_id=user.id,
            action="revoke",
            performed_by=admin_id,
            plan=PLAN_VIP,
            ends_at=membership.expires_at,
            notes=reason or "revoked by admin",
        )
    )
    if commit:
        db.commit()
        db.refresh(membership)
    return membership


def suspend_vip(db: Session, *, user: User, admin_id: str, reason: Optional[str] = None) -> Membership:
    membership = ensure_membership(db, user)
    if membership.plan == PLAN_VIP:
        membership.status = MEMBERSHIP_SUSPENDED
        membership.suspended_at = datetime.now(timezone.utc)
    db.add(MembershipEvent(user_id=user.id, action="suspend", performed_by=admin_id, plan=membership.plan, notes=reason))
    db.commit()
    db.refresh(membership)
    return membership


def limits_for(db: Session, user: User) -> dict:
    """Server-side limits used by gallery/reports/realtime features."""
    settings = get_settings()
    vip = is_vip(db, user)
    return {
        "history_days": settings.vip_history_days if vip else settings.free_history_days,
        "photo_limit": settings.vip_photo_limit if vip else settings.free_photo_limit,
        "storage_bytes": (settings.vip_storage_mb if vip else settings.free_storage_mb) * 1024 * 1024,
        "max_families": settings.max_family_groups_vip if vip else settings.max_family_groups_free,
        "vip": vip,
    }
