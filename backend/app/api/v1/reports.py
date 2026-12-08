from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_vip
from app.database.session import get_db
from app.models import MembershipEvent, Payment, User
from app.schemas.membership import MembershipEventOut
from app.schemas.payment import PaymentOut
from app.schemas.report import ReportSummary
from app.services.membership_service import is_vip, limits_for
from app.services.reports_service import build_summary, summary_to_csv, summary_to_pdf

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/summary", response_model=ReportSummary)
def summary(
    period: str = Query(default="weekly", pattern="^(daily|weekly|monthly)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportSummary:
    vip = is_vip(db, user)
    data = build_summary(db, user=user, period=period, detailed=vip)
    return ReportSummary(**data)


@router.get("/export")
def export_report(
    period: str = Query(default="weekly", pattern="^(daily|weekly|monthly)$"),
    format: str = Query(default="csv", pattern="^(csv|pdf)$"),
    user: User = Depends(require_vip),
    db: Session = Depends(get_db),
) -> Response:
    data = build_summary(db, user=user, period=period, detailed=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    if format == "csv":
        content = summary_to_csv(data)
        return Response(
            content=content.encode("utf-8-sig"),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="forgelab-{period}-{stamp}.csv"'},
        )
    pdf_bytes = summary_to_pdf(data)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="forgelab-{period}-{stamp}.pdf"'},
    )


@router.get("/membership-history", response_model=list[MembershipEventOut])
def membership_history(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[MembershipEvent]:
    return list(
        db.scalars(
            select(MembershipEvent).where(MembershipEvent.user_id == user.id).order_by(MembershipEvent.created_at.desc())
        ).all()
    )


@router.get("/payment-history", response_model=list[PaymentOut])
def payment_history(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[Payment]:
    from app.core.constants import PAYMENT_APPROVED

    return list(
        db.scalars(
            select(Payment)
            .where(Payment.user_id == user.id, Payment.status == PAYMENT_APPROVED)
            .order_by(Payment.created_at.desc())
        ).all()
    )


@router.get("/limits")
def limits(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return limits_for(db, user)
