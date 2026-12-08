from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user
from app.core.constants import PAYMENT_EXPIRED, PAYMENT_PENDING
from app.database.session import get_db
from app.models import Payment, User, VipPlan
from app.schemas.payment import PaymentInstructions, PaymentOut
from app.schemas.membership import VipPlanOut
from app.services.audit import log_activity
from app.services.notification_service import notify
from app.services.storage import ALLOWED_RECEIPT_TYPES, save_upload

router = APIRouter(prefix="/payments", tags=["payments"])


@router.get("/instructions", response_model=PaymentInstructions)
def instructions(db: Session = Depends(get_db)) -> PaymentInstructions:
    settings = get_settings()
    plans = db.scalars(select(VipPlan).where(VipPlan.active.is_(True)).order_by(VipPlan.sort_order)).all()
    return PaymentInstructions(
        currency=settings.payment_currency,
        instructions=settings.payment_instructions,
        plans=[VipPlanOut.model_validate(plan) for plan in plans],
    )


@router.post("", response_model=PaymentOut, status_code=status.HTTP_201_CREATED)
def submit_payment(
    plan_code: str = Form(...),
    transaction_ref: str = Form(..., min_length=4, max_length=128),
    method: str = Form(default="manual_transfer", max_length=64),
    receipt: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Payment:
    plan = db.scalar(select(VipPlan).where(VipPlan.code == plan_code, VipPlan.active.is_(True)))
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Membership plan not found")
    reference = transaction_ref.strip().upper()
    duplicated = db.scalar(select(Payment).where(Payment.transaction_ref == reference))
    if duplicated is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This transaction reference was already submitted")

    relative, size, mime = save_upload(receipt, subdir="receipts", allowed=ALLOWED_RECEIPT_TYPES)
    payment = Payment(
        user_id=user.id,
        plan_id=plan.id,
        plan_code=plan.code,
        days=plan.days,
        amount_cents=plan.price_cents,
        currency=plan.currency,
        method=method,
        transaction_ref=reference,
        status=PAYMENT_PENDING,
        receipt_path=relative,
        receipt_mime=mime,
        receipt_size=size,
    )
    db.add(payment)
    db.commit()
    db.refresh(payment)
    log_activity(db, user_id=user.id, action="payment_submitted", meta={"payment_id": payment.id})
    notify(
        db,
        user=user,
        type="payment",
        title="Payment submitted",
        body="Your receipt was received and is waiting for administrator verification.",
    )
    return payment


@router.get("/me", response_model=list[PaymentOut])
def my_payments(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[Payment]:
    rows = db.scalars(
        select(Payment).where(Payment.user_id == user.id).order_by(Payment.created_at.desc())
    ).all()
    return list(rows)


@router.get("/{payment_id}", response_model=PaymentOut)
def payment_detail(payment_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Payment:
    payment = db.get(Payment, payment_id)
    if payment is None or payment.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    return payment
