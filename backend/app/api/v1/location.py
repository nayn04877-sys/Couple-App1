from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_vip
from app.database.session import get_db
from app.models import (
    ConsentRecord,
    CoupleConnection,
    Device,
    FamilyMember,
    LocationConsent,
    LocationRecord,
    LocationShare,
    User,
)
from app.schemas.location import ConsentRequest, LocationOut, LocationPing, LocationState, ShareRequest
from app.schemas.common import Message
from app.services.access import accepted_couple, is_family_member
from app.services.notification_service import notify

router = APIRouter(prefix="/location", tags=["location"])


def _consent(db: Session, user_id: str) -> LocationConsent | None:
    return db.scalar(select(LocationConsent).where(LocationConsent.user_id == user_id))


def _require_consent(db: Session, user_id: str) -> LocationConsent:
    consent = _consent(db, user_id)
    if consent is None or not consent.granted:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Location consent has not been granted")
    return consent


def _shared_target_ids(db: Session, user_id: str) -> set[str]:
    couple_ids = {
        row.id
        for row in db.scalars(
            select(CoupleConnection).where(
                CoupleConnection.status == "accepted",
                (CoupleConnection.requester_id == user_id) | (CoupleConnection.partner_id == user_id),
            )
        ).all()
    }
    family_ids = {
        row.family_id
        for row in db.scalars(
            select(FamilyMember).where(FamilyMember.user_id == user_id, FamilyMember.status == "active")
        ).all()
    }
    return couple_ids | family_ids


@router.get("/consent", response_model=LocationState)
def get_consent(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> LocationState:
    consent = _consent(db, user.id)
    shares = db.scalars(select(LocationShare).where(LocationShare.user_id == user.id)).all()
    return LocationState(
        consent_granted=bool(consent and consent.granted),
        retention_days=consent.retention_days if consent else 7,
        shares=[
            {"scope": s.scope, "target_id": s.target_id, "enabled": s.enabled}
            for s in shares
        ],
    )


@router.post("/consent", response_model=LocationState)
def set_consent(payload: ConsentRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> LocationState:
    consent = _consent(db, user.id)
    now = datetime.now(timezone.utc)
    if consent is None:
        consent = LocationConsent(user_id=user.id)
    consent.granted = payload.granted
    consent.retention_days = payload.retention_days
    if payload.granted:
        consent.granted_at = now
        consent.revoked_at = None
    else:
        consent.revoked_at = now
        for share in db.scalars(select(LocationShare).where(LocationShare.user_id == user.id)).all():
            share.enabled = False
            share.stopped_at = now
            db.add(share)
    db.add(consent)
    record = db.scalar(select(ConsentRecord).where(ConsentRecord.user_id == user.id, ConsentRecord.scope == "location"))
    if record is None:
        record = ConsentRecord(user_id=user.id, scope="location")
    record.granted = payload.granted
    record.granted_at = consent.granted_at
    record.revoked_at = consent.revoked_at
    record.note = payload.note
    db.add(record)
    db.commit()
    return get_consent(user, db)


@router.get("/shares")
def list_shares(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(LocationShare).where(LocationShare.user_id == user.id)).all()
    return [{"scope": row.scope, "target_id": row.target_id, "enabled": row.enabled} for row in rows]


@router.post("/share", response_model=Message)
def set_share(payload: ShareRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Message:
    _require_consent(db, user.id)
    if payload.scope == "couple":
        couple = db.get(CoupleConnection, payload.target_id)
        if couple is None or couple.status != "accepted" or user.id not in {couple.requester_id, couple.partner_id}:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Active couple connection required")
    else:
        if not is_family_member(db, payload.target_id, user.id):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Active family membership required")
    share = db.scalar(
        select(LocationShare).where(
            LocationShare.user_id == user.id,
            LocationShare.scope == payload.scope,
            LocationShare.target_id == payload.target_id,
        )
    )
    if share is None:
        share = LocationShare(user_id=user.id, scope=payload.scope, target_id=payload.target_id)
    share.enabled = payload.enabled
    share.stopped_at = None if payload.enabled else datetime.now(timezone.utc)
    db.add(share)
    db.commit()
    return Message(message="Location sharing updated")


@router.delete("/share/{scope}/{target_id}", response_model=Message)
def stop_share(scope: str, target_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Message:
    share = db.scalar(
        select(LocationShare).where(
            LocationShare.user_id == user.id,
            LocationShare.scope == scope,
            LocationShare.target_id == target_id,
        )
    )
    if share is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Share not found")
    share.enabled = False
    share.stopped_at = datetime.now(timezone.utc)
    db.add(share)
    db.commit()
    return Message(message="Location sharing stopped")


@router.post("/ping", response_model=LocationOut)
def ping(payload: LocationPing, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> LocationRecord:
    consent = _require_consent(db, user.id)
    active = db.scalar(select(LocationShare).where(LocationShare.user_id == user.id, LocationShare.enabled.is_(True)))
    if active is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Enable a location share before sending updates")
    device = None
    if payload.hardware_id:
        device = db.scalar(select(Device).where(Device.user_id == user.id, Device.hardware_id == payload.hardware_id))
    record = LocationRecord(
        user_id=user.id,
        device_id=device.id if device else None,
        latitude=payload.latitude,
        longitude=payload.longitude,
        accuracy_m=payload.accuracy_m,
        recorded_at=datetime.now(timezone.utc),
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    cutoff = datetime.now(timezone.utc) - timedelta(days=consent.retention_days)
    expired = db.scalars(select(LocationRecord).where(LocationRecord.user_id == user.id, LocationRecord.recorded_at < cutoff)).all()
    for row in expired:
        db.delete(row)
    db.commit()
    return record


def _assert_viewer_allowed(db: Session, viewer: User, target_id: str) -> None:
    if viewer.id == target_id:
        return
    _require_consent(db, target_id)
    shared = _shared_target_ids(db, viewer.id)
    if not shared:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No couple or family connection")
    active_share = db.scalar(
        select(LocationShare).where(
            LocationShare.user_id == target_id,
            LocationShare.enabled.is_(True),
            LocationShare.target_id.in_(shared),
        )
    )
    if active_share is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This user is not sharing their location with you")


@router.get("/live/{target_id}", response_model=LocationOut)
def live_location(target_id: str, viewer: User = Depends(get_current_user), db: Session = Depends(get_db)) -> LocationRecord:
    _assert_viewer_allowed(db, viewer, target_id)
    record = db.scalar(
        select(LocationRecord).where(LocationRecord.user_id == target_id).order_by(LocationRecord.recorded_at.desc()).limit(1)
    )
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No location shared yet")
    return record


@router.get("/history/{target_id}", response_model=list[LocationOut])
def location_history(
    target_id: str,
    days: int = Query(default=7, ge=1, le=365),
    viewer: User = Depends(require_vip),
    db: Session = Depends(get_db),
) -> list[LocationRecord]:
    _assert_viewer_allowed(db, viewer, target_id)
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    rows = db.scalars(
        select(LocationRecord)
        .where(LocationRecord.user_id == target_id, LocationRecord.recorded_at >= cutoff)
        .order_by(LocationRecord.recorded_at.desc())
        .limit(2000)
    ).all()
    return list(rows)


@router.delete("/history", response_model=Message)
def clear_history(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Message:
    rows = db.scalars(select(LocationRecord).where(LocationRecord.user_id == user.id)).all()
    count = len(rows)
    for row in rows:
        db.delete(row)
    db.commit()
    return Message(message=f"Deleted {count} location records")


@router.get("/partners")
def location_partners(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    """People who currently share their location with the authenticated user."""
    shared = _shared_target_ids(db, user.id)
    targets = []
    if shared:
        targets = db.scalars(
            select(LocationShare).where(
                LocationShare.enabled.is_(True),
                LocationShare.user_id != user.id,
                LocationShare.target_id.in_(shared),
            )
        ).all()
    result = []
    for share in targets:
        target_user = db.get(User, share.user_id)
        latest = db.scalar(
            select(LocationRecord)
            .where(LocationRecord.user_id == share.user_id)
            .order_by(LocationRecord.recorded_at.desc())
            .limit(1)
        )
        result.append(
            {
                "user_id": share.user_id,
                "username": target_user.username if target_user else None,
                "scope": share.scope,
                "last_location": {
                    "latitude": latest.latitude,
                    "longitude": latest.longitude,
                    "accuracy_m": latest.accuracy_m,
                    "recorded_at": latest.recorded_at.isoformat(),
                }
                if latest
                else None,
            }
        )
    return result
