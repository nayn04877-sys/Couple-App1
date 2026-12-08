from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.deps import require_admin
from app.core.constants import (
    PAYMENT_APPROVED,
    PAYMENT_PENDING,
    PAYMENT_REJECTED,
)
from app.core.rate_limit import client_ip
from app.database.session import get_db
from app.models import (
    ActivationCode,
    ActivityLog,
    AdminLog,
    AppSetting,
    Device,
    Membership,
    MembershipEvent,
    Payment,
    SharedPhoto,
    User,
)
from app.models import Session as UserSession
from app.schemas.admin import (
    AdminActionRequest,
    AdminLogOut,
    AdminStats,
    AdminUserDetail,
    AdminUserOut,
    OnlineDevice,
    PlanUpdate,
    SettingUpdate,
    SettingsMap,
)
from app.schemas.common import Message, Page
from app.schemas.membership import GrantVipRequest, MembershipOut, VipPlanOut
from app.schemas.payment import (
    ActivationCodeCreate,
    ActivationCodeOut,
    ApprovePaymentRequest,
    PaymentAdminOut,
    RejectPaymentRequest,
)
from app.services.audit import log_admin
from app.services.membership_service import (
    grant_vip,
    membership_snapshot,
    refresh_status,
    revoke_vip,
    suspend_vip,
)
from app.services.notification_service import notify
from app.services.storage import resolve_path

router = APIRouter(prefix="/admin", tags=["admin"])


def _get_user_or_404(db: Session, user_id: str) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


def _admin_user_out(user: User, membership: Membership | None) -> AdminUserOut:
    return AdminUserOut(
        id=user.id,
        public_id=user.public_id,
        email=user.email,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        status=user.status,
        email_verified=user.email_verified,
        created_at=user.created_at,
        last_login_at=user.last_login_at,
        plan=membership.plan if membership else "free",
        membership_status=membership.status if membership else "none",
        vip_expires_at=membership.expires_at if membership else None,
    )


@router.get("/users", response_model=Page[AdminUserOut])
def list_users(
    q: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    plan: str | None = None,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Page[AdminUserOut]:
    query = select(User).outerjoin(Membership, Membership.user_id == User.id)
    if q:
        like = f"%{q.strip().lower()}%"
        query = query.where(
            or_(
                func.lower(User.email).like(like),
                func.lower(User.username).like(like),
                func.lower(User.public_id).like(like),
            )
        )
    if status_filter:
        query = query.where(User.status == status_filter)
    if plan:
        query = query.where(Membership.plan == plan)
    total = int(db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    rows = db.execute(
        query.order_by(User.created_at.desc()).offset((page - 1) * size).limit(size)
    ).all()
    items = []
    for row in rows:
        user = row[0]
        membership = db.scalar(select(Membership).where(Membership.user_id == user.id))
        if membership:
            refresh_status(db, membership)
        items.append(_admin_user_out(user, membership))
    return Page(items=items, total=total, page=page, size=size, pages=max(1, (total + size - 1) // size))


@router.get("/users/{user_id}", response_model=AdminUserDetail)
def user_detail(user_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> AdminUserDetail:
    user = _get_user_or_404(db, user_id)
    membership = db.scalar(select(Membership).where(Membership.user_id == user.id))
    if membership:
        refresh_status(db, membership)
    base = _admin_user_out(user, membership)
    history = db.scalars(
        select(MembershipEvent).where(MembershipEvent.user_id == user.id).order_by(MembershipEvent.created_at.desc()).limit(20)
    ).all()
    return AdminUserDetail(
        **base.model_dump(),
        device_count=int(db.scalar(select(func.count(Device.id)).where(Device.user_id == user.id)) or 0),
        photo_count=int(db.scalar(select(func.count(SharedPhoto.id)).where(SharedPhoto.owner_id == user.id)) or 0),
        payment_count=int(db.scalar(select(func.count(Payment.id)).where(Payment.user_id == user.id)) or 0),
        membership_history=[
            {
                "action": event.action,
                "starts_at": event.starts_at.isoformat() if event.starts_at else None,
                "ends_at": event.ends_at.isoformat() if event.ends_at else None,
                "notes": event.notes,
                "created_at": event.created_at.isoformat(),
            }
            for event in history
        ],
    )


@router.post("/users/{user_id}/vip", response_model=MembershipOut)
def admin_grant_vip(
    user_id: str,
    payload: GrantVipRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> MembershipOut:
    user = _get_user_or_404(db, user_id)
    grant_vip(db, user=user, days=payload.days, granted_by=admin.id, action="admin_grant", notes=payload.notes)
    log_admin(db, admin_id=admin.id, action="grant_vip", target_user_id=user.id, detail={"days": payload.days}, ip_address=client_ip(request))
    notify(db, user=user, type="vip_expiry", title="VIP activated", body=f"An administrator granted {payload.days} days of VIP.")
    membership, _, features, days = membership_snapshot(db, user)
    return MembershipOut(
        plan=membership.plan,
        status=membership.status,
        started_at=membership.started_at,
        expires_at=membership.expires_at,
        days_remaining=days,
        is_vip=membership.plan == "vip" and membership.status == "active",
        features=features,
    )


@router.post("/users/{user_id}/vip/revoke", response_model=Message)
def admin_revoke_vip(
    user_id: str,
    payload: AdminActionRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Message:
    user = _get_user_or_404(db, user_id)
    revoke_vip(db, user=user, admin_id=admin.id, reason=payload.reason)
    log_admin(db, admin_id=admin.id, action="revoke_vip", target_user_id=user.id, detail={"reason": payload.reason}, ip_address=client_ip(request))
    notify(db, user=user, type="vip_expiry", title="VIP revoked", body="Your VIP membership was revoked by an administrator.")
    return Message(message="VIP revoked")


@router.post("/users/{user_id}/vip/suspend", response_model=Message)
def admin_suspend_vip(
    user_id: str,
    payload: AdminActionRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Message:
    user = _get_user_or_404(db, user_id)
    suspend_vip(db, user=user, admin_id=admin.id, reason=payload.reason)
    log_admin(db, admin_id=admin.id, action="suspend_vip", target_user_id=user.id, detail={"reason": payload.reason}, ip_address=client_ip(request))
    return Message(message="VIP suspended")


@router.post("/users/{user_id}/status/{action}", response_model=Message)
def admin_set_status(
    user_id: str,
    action: str,
    payload: AdminActionRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Message:
    mapping = {"suspend": "suspended", "reactivate": "active", "ban": "banned", "unban": "active"}
    if action not in mapping:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported action")
    user = _get_user_or_404(db, user_id)
    if user.id == admin.id and action in {"suspend", "ban"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot suspend your own account")
    user.status = mapping[action]
    if action in {"suspend", "ban"}:
        now = datetime.now(timezone.utc)
        for session in db.scalars(select(UserSession).where(UserSession.user_id == user.id)).all():
            if session.revoked_at is None:
                session.revoked_at = now
                db.add(session)
    db.add(user)
    db.commit()
    log_admin(db, admin_id=admin.id, action=f"account_{action}", target_user_id=user.id, detail={"reason": payload.reason}, ip_address=client_ip(request))
    return Message(message=f"Account {action} applied")


@router.delete("/users/{user_id}", response_model=Message)
def admin_delete_user(
    user_id: str,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Message:
    user = _get_user_or_404(db, user_id)
    if user.id == admin.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot delete your own account")
    now = datetime.now(timezone.utc)
    user.status = "deleted"
    user.deleted_at = now
    user.email = f"deleted+{user.id}@forgelab.invalid"
    user.username = f"deleted_{user.id[:8]}"
    db.add(user)
    for session in db.scalars(select(UserSession).where(UserSession.user_id == user.id)).all():
        session.revoked_at = session.revoked_at or now
        db.add(session)
    db.commit()
    log_admin(db, admin_id=admin.id, action="delete_user", target_user_id=user.id, ip_address=client_ip(request))
    return Message(message="User deleted")


@router.post("/users/{user_id}/sessions/revoke", response_model=Message)
def admin_revoke_sessions(
    user_id: str,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Message:
    user = _get_user_or_404(db, user_id)
    now = datetime.now(timezone.utc)
    for session in db.scalars(select(UserSession).where(UserSession.user_id == user.id)).all():
        if session.revoked_at is None:
            session.revoked_at = now
            db.add(session)
    db.commit()
    log_admin(db, admin_id=admin.id, action="revoke_sessions", target_user_id=user.id, ip_address=client_ip(request))
    return Message(message="All sessions revoked")


@router.get("/payments", response_model=Page[PaymentAdminOut])
def list_payments(
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Page[PaymentAdminOut]:
    query = select(Payment).join(User, User.id == Payment.user_id)
    if status_filter:
        query = query.where(Payment.status == status_filter)
    total = int(db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    rows = db.execute(
        query.order_by(Payment.created_at.desc()).offset((page - 1) * size).limit(size)
    ).all()
    items = []
    for row in rows:
        payment = row[0]
        user = db.get(User, payment.user_id)
        data = PaymentAdminOut.model_validate(payment)
        data.user_email = user.email if user else None
        data.user_username = user.username if user else None
        data.receipt_available = bool(payment.receipt_path)
        items.append(data)
    return Page(items=items, total=total, page=page, size=size, pages=max(1, (total + size - 1) // size))


@router.get("/payments/{payment_id}/receipt")
def admin_payment_receipt(payment_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    payment = db.get(Payment, payment_id)
    if payment is None or not payment.receipt_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found")
    target = resolve_path(payment.receipt_path)
    if not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt file missing")
    return FileResponse(target, media_type=payment.receipt_mime or "application/octet-stream", filename=f"receipt-{payment.transaction_ref}{target.suffix}")


@router.post("/payments/{payment_id}/approve", response_model=PaymentAdminOut)
def approve_payment(
    payment_id: str,
    payload: ApprovePaymentRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PaymentAdminOut:
    payment = db.get(Payment, payment_id)
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    if payment.status != PAYMENT_PENDING:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Payment already {payment.status}")
    user = _get_user_or_404(db, payment.user_id)
    days = payload.days or payment.days
    membership = grant_vip(
        db,
        user=user,
        days=days,
        granted_by=admin.id,
        action="payment_approved",
        notes=f"payment:{payment.id}",
    )
    payment.status = PAYMENT_APPROVED
    payment.reviewed_by = admin.id
    payment.reviewed_at = datetime.now(timezone.utc)
    payment.admin_notes = payload.admin_notes
    payment.vip_starts_at = membership.started_at
    payment.vip_expires_at = membership.expires_at
    db.add(payment)
    db.commit()
    db.refresh(payment)
    log_admin(
        db,
        admin_id=admin.id,
        action="approve_payment",
        target_user_id=user.id,
        detail={"payment_id": payment.id, "days": days},
        ip_address=client_ip(request),
    )
    notify(
        db,
        user=user,
        type="payment",
        title="VIP payment approved",
        body=f"{days} days of VIP were activated. Thank you for supporting ForgeLab.",
    )
    result = PaymentAdminOut.model_validate(payment)
    result.user_email = user.email
    result.user_username = user.username
    result.receipt_available = bool(payment.receipt_path)
    return result


@router.post("/payments/{payment_id}/reject", response_model=PaymentAdminOut)
def reject_payment(
    payment_id: str,
    payload: RejectPaymentRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PaymentAdminOut:
    payment = db.get(Payment, payment_id)
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    if payment.status != PAYMENT_PENDING:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Payment already {payment.status}")
    payment.status = PAYMENT_REJECTED
    payment.reviewed_by = admin.id
    payment.reviewed_at = datetime.now(timezone.utc)
    payment.admin_notes = payload.admin_notes
    db.add(payment)
    db.commit()
    db.refresh(payment)
    user = db.get(User, payment.user_id)
    log_admin(db, admin_id=admin.id, action="reject_payment", target_user_id=payment.user_id, detail={"payment_id": payment.id}, ip_address=client_ip(request))
    if user:
        notify(db, user=user, type="payment", title="Payment rejected", body=payload.admin_notes)
    result = PaymentAdminOut.model_validate(payment)
    result.user_email = user.email if user else None
    result.user_username = user.username if user else None
    result.receipt_available = bool(payment.receipt_path)
    return result


@router.get("/activation-codes", response_model=list[ActivationCodeOut])
def list_codes(admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> list[ActivationCode]:
    return list(db.scalars(select(ActivationCode).order_by(ActivationCode.created_at.desc()).limit(200)).all())


@router.post("/activation-codes", response_model=list[ActivationCodeOut], status_code=status.HTTP_201_CREATED)
def create_codes(
    payload: ActivationCodeCreate,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[ActivationCode]:
    created = []
    expires_at = None
    if payload.expires_in_days:
        expires_at = datetime.now(timezone.utc) + timedelta(days=payload.expires_in_days)
    for _ in range(payload.count):
        code = ActivationCode(
            code=f"FL-{secrets.token_hex(4).upper()}-{secrets.token_hex(4).upper()}",
            days=payload.days,
            created_by=admin.id,
            expires_at=expires_at,
        )
        db.add(code)
        created.append(code)
    db.commit()
    for code in created:
        db.refresh(code)
    log_admin(db, admin_id=admin.id, action="create_activation_codes", detail={"count": payload.count, "days": payload.days}, ip_address=client_ip(request))
    return created


@router.delete("/activation-codes/{code_id}", response_model=Message)
def revoke_code(
    code_id: str,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Message:
    code = db.get(ActivationCode, code_id)
    if code is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activation code not found")
    code.active = False
    code.revoked_at = datetime.now(timezone.utc)
    db.add(code)
    db.commit()
    log_admin(db, admin_id=admin.id, action="revoke_activation_code", detail={"code_id": code_id}, ip_address=client_ip(request))
    return Message(message="Activation code revoked")


@router.get("/stats", response_model=AdminStats)
def stats(admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> AdminStats:
    now = datetime.now(timezone.utc)

    def count(query) -> int:
        return int(db.scalar(query) or 0)

    total_users = count(select(func.count(User.id)))
    active_users = count(select(func.count(User.id)).where(User.status == "active"))
    suspended_users = count(select(func.count(User.id)).where(User.status == "suspended"))
    banned_users = count(select(func.count(User.id)).where(User.status == "banned"))
    vip_users = count(
        select(func.count(Membership.id)).where(
            Membership.plan == "vip",
            Membership.status == "active",
            Membership.expires_at > now,
        )
    )
    pending_payments = count(select(func.count(Payment.id)).where(Payment.status == PAYMENT_PENDING))
    revenue = int(
        db.scalar(select(func.coalesce(func.sum(Payment.amount_cents), 0)).where(Payment.status == PAYMENT_APPROVED)) or 0
    )
    devices_online = count(select(func.count(Device.id)).where(Device.online.is_(True)))
    photos = count(select(func.count(SharedPhoto.id)))
    expiring = count(
        select(func.count(Membership.id)).where(
            Membership.plan == "vip",
            Membership.status == "active",
            Membership.expires_at <= now + timedelta(days=7),
            Membership.expires_at > now,
        )
    )
    return AdminStats(
        total_users=total_users,
        active_users=active_users,
        suspended_users=suspended_users,
        banned_users=banned_users,
        vip_users=vip_users,
        free_users=max(0, total_users - vip_users),
        pending_payments=pending_payments,
        revenue_cents=revenue,
        devices_online=devices_online,
        photos=photos,
        memberships_expiring_7d=expiring,
        generated_at=now,
    )


@router.get("/logs/activity", response_model=list[dict])
def activity_logs(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.scalars(select(ActivityLog).order_by(ActivityLog.created_at.desc()).offset((page - 1) * size).limit(size)).all()
    return [
        {
            "id": row.id,
            "user_id": row.user_id,
            "action": row.action,
            "ip_address": row.ip_address,
            "meta": row.meta,
            "created_at": row.created_at.isoformat(),
        }
        for row in rows
    ]


@router.get("/logs/admin", response_model=list[AdminLogOut])
def admin_logs(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[AdminLog]:
    return list(db.scalars(select(AdminLog).order_by(AdminLog.created_at.desc()).offset((page - 1) * size).limit(size)).all())


@router.get("/devices", response_model=list[OnlineDevice])
def online_devices(admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> list[OnlineDevice]:
    rows = db.execute(
        select(Device, User.username).join(User, User.id == Device.user_id).order_by(Device.last_sync_at.desc()).limit(100)
    ).all()
    return [
        OnlineDevice(
            id=device.id,
            user_id=device.user_id,
            username=username,
            model=device.model,
            battery_percent=device.battery_percent,
            charging=device.charging,
            last_sync_at=device.last_sync_at,
            online=device.online,
        )
        for device, username in rows
    ]


@router.get("/plans", response_model=list[VipPlanOut])
def admin_plans(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    from app.models import VipPlan

    return list(db.scalars(select(VipPlan).order_by(VipPlan.sort_order)).all())


@router.patch("/plans/{plan_id}", response_model=VipPlanOut)
def update_plan(
    plan_id: str,
    payload: PlanUpdate,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    from app.models import VipPlan

    plan = db.get(VipPlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(plan, field, value)
    db.add(plan)
    db.commit()
    db.refresh(plan)
    log_admin(db, admin_id=admin.id, action="update_plan", detail={"plan_id": plan.id}, ip_address=client_ip(request))
    return plan


@router.get("/settings", response_model=SettingsMap)
def get_settings_map(admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> SettingsMap:
    rows = db.scalars(select(AppSetting)).all()
    return SettingsMap(values={row.key: row.value or "" for row in rows})


@router.put("/settings/{key}", response_model=SettingsMap)
def set_setting(
    key: str,
    payload: SettingUpdate,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SettingsMap:
    allowed = {"payment_instructions", "storage_limit_mb", "maintenance_mode", "support_contact", "vip_price_note"}
    if key not in allowed:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Setting '{key}' is not configurable")
    row = db.scalar(select(AppSetting).where(AppSetting.key == key))
    if row is None:
        row = AppSetting(key=key)
    row.value = payload.value
    db.add(row)
    db.commit()
    log_admin(db, admin_id=admin.id, action="update_setting", detail={"key": key}, ip_address=client_ip(request))
    rows = db.scalars(select(AppSetting)).all()
    return SettingsMap(values={item.key: item.value or "" for item in rows})
