from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models import ActivationCode, MembershipEvent, User, VipPlan
from app.schemas.common import Message
from app.schemas.membership import ActivationRequest, MembershipEventOut, MembershipOut, VipPlanOut
from app.services.membership_service import grant_vip, membership_snapshot
from app.services.notification_service import notify

router = APIRouter(prefix="/membership", tags=["membership"])


@router.get("/me", response_model=MembershipOut)
def my_membership(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> MembershipOut:
    membership, vip, features, days = membership_snapshot(db, user)
    return MembershipOut(
        plan=membership.plan,
        status=membership.status,
        started_at=membership.started_at,
        expires_at=membership.expires_at,
        days_remaining=days,
        is_vip=vip,
        features=features,
        suspended=membership.status == "suspended",
    )


@router.get("/plans", response_model=list[VipPlanOut])
def plans(db: Session = Depends(get_db)) -> list[VipPlan]:
    rows = db.scalars(select(VipPlan).where(VipPlan.active.is_(True)).order_by(VipPlan.sort_order)).all()
    return list(rows)


@router.get("/history", response_model=list[MembershipEventOut])
def history(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[MembershipEvent]:
    rows = db.scalars(
        select(MembershipEvent).where(MembershipEvent.user_id == user.id).order_by(MembershipEvent.created_at.desc())
    ).all()
    return list(rows)


@router.post("/activate", response_model=MembershipOut)
def activate_code(
    payload: ActivationRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MembershipOut:
    code = db.scalar(select(ActivationCode).where(ActivationCode.code == payload.code.strip().upper()))
    if code is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activation code not found")
    if not code.active or code.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Activation code is not active")
    if code.used_by is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Activation code already used")
    if code.expires_at is not None:
        expires = code.expires_at if code.expires_at.tzinfo else code.expires_at.replace(tzinfo=timezone.utc)
        if expires <= datetime.now(timezone.utc):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Activation code expired")

    code.used_by = user.id
    code.used_at = datetime.now(timezone.utc)
    code.active = False
    db.add(code)
    grant_vip(db, user=user, days=code.days, granted_by="activation_code", action="activate_code", commit=False)
    db.commit()
    notify(
        db,
        user=user,
        type="vip_expiry",
        title="VIP activated",
        body=f"Your VIP membership is active for {code.days} days.",
    )
    membership, _, features, days = membership_snapshot(db, user)
    return MembershipOut(
        plan=membership.plan,
        status=membership.status,
        started_at=membership.started_at,
        expires_at=membership.expires_at,
        days_remaining=days,
        is_vip=True,
        features=features,
    )
