from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.constants import (
    CONSENT_LOCATION,
    CONSENT_MONITORING,
    CONSENT_USAGE_STATS,
)
from app.core.deps import get_current_user, require_vip
from app.database.session import get_db
from app.models import AppUsageRecord, ConsentRecord, Device, MonitoringRecord, User
from app.schemas.device import AppUsageBatch, AppUsageOut, ConsentUpdate, UsageSummary
from app.services.access import can_view_device
from app.services.membership_service import is_vip, limits_for

router = APIRouter(prefix="/monitoring", tags=["monitoring"])


def consent_granted(db: Session, user_id: str, scope: str) -> bool:
    row = db.scalar(select(ConsentRecord).where(ConsentRecord.user_id == user_id, ConsentRecord.scope == scope))
    return bool(row and row.granted)


@router.get("/consent")
def list_consent(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(ConsentRecord).where(ConsentRecord.user_id == user.id)).all()
    return [
        {
            "scope": row.scope,
            "granted": row.granted,
            "granted_at": row.granted_at.isoformat() if row.granted_at else None,
            "revoked_at": row.revoked_at.isoformat() if row.revoked_at else None,
            "note": row.note,
        }
        for row in rows
    ]


@router.post("/consent")
def set_consent(payload: ConsentUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    if payload.scope == CONSENT_LOCATION and payload.granted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Use /api/v1/location/consent to control location sharing",
        )
    row = db.scalar(select(ConsentRecord).where(ConsentRecord.user_id == user.id, ConsentRecord.scope == payload.scope))
    now = datetime.now(timezone.utc)
    if row is None:
        row = ConsentRecord(user_id=user.id, scope=payload.scope, granted=payload.granted)
    row.granted = payload.granted
    row.note = payload.note
    if payload.granted:
        row.granted_at = now
        row.revoked_at = None
    else:
        row.revoked_at = now
    db.add(row)
    db.commit()
    return {"scope": row.scope, "granted": row.granted, "granted_at": row.granted_at.isoformat() if row.granted_at else None}


@router.post("/usage")
def submit_usage(payload: AppUsageBatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    if not consent_granted(db, user.id, CONSENT_USAGE_STATS):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usage access consent has not been granted",
        )
    device = db.scalar(select(Device).where(Device.user_id == user.id, Device.hardware_id == payload.hardware_id))
    if device is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Register the device first")
    saved = 0
    for entry in payload.entries:
        if entry.usage_date > datetime.now(timezone.utc).date():
            continue
        row = db.scalar(
            select(AppUsageRecord).where(
                AppUsageRecord.device_id == device.id,
                AppUsageRecord.package_name == entry.package_name,
                AppUsageRecord.usage_date == entry.usage_date,
            )
        )
        if row is None:
            row = AppUsageRecord(
                device_id=device.id,
                user_id=user.id,
                package_name=entry.package_name,
                usage_date=entry.usage_date,
            )
        row.app_label = entry.app_label
        row.usage_seconds = entry.usage_seconds
        row.last_time_used = entry.last_time_used
        db.add(row)
        saved += 1
    db.commit()
    return {"saved": saved, "device_id": device.id}


@router.get("/usage/summary", response_model=UsageSummary)
def usage_summary(
    days: int = Query(default=7, ge=1, le=90),
    device_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UsageSummary:
    limits = limits_for(db, user)
    vip = limits["vip"]
    effective_days = days if vip else min(days, 7)
    start = datetime.now(timezone.utc).date() - timedelta(days=effective_days - 1)

    query = select(AppUsageRecord).where(AppUsageRecord.user_id == user.id, AppUsageRecord.usage_date >= start)
    if device_id:
        device = db.get(Device, device_id)
        if device is None or not can_view_device(db, user, device):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Device not accessible")
        query = query.where(AppUsageRecord.device_id == device_id)

    daily_rows = db.execute(
        select(AppUsageRecord.usage_date, func.sum(AppUsageRecord.usage_seconds))
        .where(AppUsageRecord.user_id == user.id, AppUsageRecord.usage_date >= start)
        .group_by(AppUsageRecord.usage_date)
        .order_by(AppUsageRecord.usage_date)
    ).all()
    daily_totals = [{"date": row[0].isoformat(), "seconds": int(row[1] or 0)} for row in daily_rows]
    total = sum(item["seconds"] for item in daily_totals)

    top_rows = db.execute(
        select(
            AppUsageRecord.package_name,
            AppUsageRecord.app_label,
            func.sum(AppUsageRecord.usage_seconds).label("total"),
        )
        .where(AppUsageRecord.user_id == user.id, AppUsageRecord.usage_date >= start)
        .group_by(AppUsageRecord.package_name, AppUsageRecord.app_label)
        .order_by(func.sum(AppUsageRecord.usage_seconds).desc())
        .limit(10 if vip else 3)
    ).all()
    top_apps = [
        AppUsageOut(
            package_name=row[0],
            app_label=row[1],
            usage_seconds=int(row[2] or 0),
            usage_date=datetime.now(timezone.utc).date(),
        )
        for row in top_rows
    ]

    timeline = []
    if vip:
        timeline = [
            AppUsageOut(
                package_name=row.package_name,
                app_label=row.app_label,
                usage_seconds=row.usage_seconds,
                usage_date=row.usage_date,
            )
            for row in db.scalars(query.order_by(AppUsageRecord.usage_date.desc()).limit(200)).all()
        ]

    return UsageSummary(
        days=effective_days,
        total_seconds=total,
        daily_average_seconds=int(total / effective_days) if effective_days else 0,
        top_apps=top_apps,
        daily_totals=daily_totals,
        detailed=vip,
        timeline=timeline,
    )


@router.get("/battery/analytics")
def battery_analytics(
    device_id: str,
    hours: int = Query(default=48, ge=1, le=720),
    user: User = Depends(require_vip),
    db: Session = Depends(get_db),
) -> dict:
    device = db.get(Device, device_id)
    if device is None or not can_view_device(db, user, device):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found")
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    rows = db.scalars(
        select(MonitoringRecord)
        .where(MonitoringRecord.device_id == device.id, MonitoringRecord.recorded_at >= cutoff)
        .order_by(MonitoringRecord.recorded_at)
    ).all()
    values = [row.battery_percent for row in rows if row.battery_percent is not None]
    temps = [row.battery_temp_c for row in rows if row.battery_temp_c is not None]
    charging_minutes = sum(1 for row in rows if row.charging)
    return {
        "device_id": device.id,
        "hours": hours,
        "samples": len(rows),
        "average": round(sum(values) / len(values), 1) if values else None,
        "minimum": min(values) if values else None,
        "maximum": max(values) if values else None,
        "temperature_average": round(sum(temps) / len(temps), 1) if temps else None,
        "charging_samples": charging_minutes,
        "series": [
            {
                "battery": row.battery_percent,
                "charging": row.charging,
                "temperature": row.battery_temp_c,
                "at": row.recorded_at.isoformat(),
            }
            for row in rows
        ],
    }


@router.get("/dashboard")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    devices = db.scalars(select(Device).where(Device.user_id == user.id)).all()
    today = datetime.now(timezone.utc).date()
    screen_seconds = int(
        db.scalar(
            select(func.coalesce(func.sum(AppUsageRecord.usage_seconds), 0)).where(
                AppUsageRecord.user_id == user.id, AppUsageRecord.usage_date == today
            )
        )
        or 0
    )
    return {
        "devices": [
            {
                "id": device.id,
                "name": device.name or device.model,
                "battery_percent": device.battery_percent,
                "charging": device.charging,
                "online": device.online,
                "last_sync_at": device.last_sync_at.isoformat() if device.last_sync_at else None,
            }
            for device in devices
        ],
        "screen_time_seconds": screen_seconds,
        "vip": is_vip(db, user),
        "consent": {
            "monitoring": consent_granted(db, user.id, CONSENT_MONITORING),
            "usage_stats": consent_granted(db, user.id, CONSENT_USAGE_STATS),
        },
    }
