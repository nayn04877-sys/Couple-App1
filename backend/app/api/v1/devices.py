from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user
from app.database.session import get_db
from app.models import Device, DeviceConnection, MonitoringRecord, User
from app.schemas.common import Message
from app.schemas.device import DeviceOut, DeviceRegister, DeviceSync, MonitoringPoint, SyncResult
from app.services.access import accepted_couple, can_view_device, shared_family
from app.services.membership_service import limits_for
from app.services.notification_service import notify

router = APIRouter(prefix="/devices", tags=["devices"])


def _device_out(device: Device, db: Session) -> DeviceOut:
    owner = db.get(User, device.user_id)
    data = DeviceOut.model_validate(device)
    data.owner_id = device.user_id
    data.owner_username = owner.username if owner else None
    return data


@router.post("/register", response_model=DeviceOut, status_code=status.HTTP_201_CREATED)
def register_device(payload: DeviceRegister, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> DeviceOut:
    device = db.scalar(select(Device).where(Device.user_id == user.id, Device.hardware_id == payload.hardware_id))
    if device is None:
        device = Device(user_id=user.id, hardware_id=payload.hardware_id)
    for field, value in payload.model_dump(exclude={"hardware_id"}).items():
        if value is not None:
            setattr(device, field, value)
    device.online = True
    db.add(device)
    db.commit()
    db.refresh(device)
    return _device_out(device, db)


@router.get("", response_model=list[DeviceOut])
def list_devices(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[DeviceOut]:
    rows = db.scalars(select(Device).where(Device.user_id == user.id).order_by(Device.created_at)).all()
    return [_device_out(device, db) for device in rows]


@router.post("/sync", response_model=SyncResult)
def sync_device(payload: DeviceSync, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> SyncResult:
    device = db.scalar(select(Device).where(Device.user_id == user.id, Device.hardware_id == payload.hardware_id))
    if device is None:
        device = Device(user_id=user.id, hardware_id=payload.hardware_id)
        db.add(device)
        db.flush()

    previous_battery = device.battery_percent
    previous_charging = device.charging
    previous_online = device.online
    now = datetime.now(timezone.utc)
    data = payload.model_dump(exclude={"hardware_id"})
    for field, value in data.items():
        if value is not None:
            setattr(device, field, value)
    device.last_sync_at = now
    device.online = payload.online
    db.add(device)

    record = MonitoringRecord(
        device_id=device.id,
        user_id=user.id,
        battery_percent=payload.battery_percent,
        charging=payload.charging,
        battery_temp_c=payload.battery_temp_c,
        network_type=payload.network_type,
        wifi_connected=payload.wifi_connected,
        storage_free_bytes=payload.storage_free_bytes,
        ram_available_bytes=payload.ram_available_bytes,
        uptime_seconds=payload.uptime_seconds,
        online=payload.online,
        recorded_at=now,
    )
    db.add(record)
    db.commit()
    db.refresh(device)
    db.refresh(record)

    if payload.battery_percent is not None and payload.battery_percent <= 15 and (previous_battery is None or previous_battery > 15):
        notify(db, user=user, type="low_battery", title="Low battery", body=f"{device.model or 'Your device'} is at {payload.battery_percent}%.")
    if payload.charging is True and previous_charging is not True:
        notify(db, user=user, type="charging", title="Charging started", body=f"{device.model or 'Your device'} is now charging.")
    if previous_online is False and payload.online is True:
        notify(db, user=user, type="device_online", title="Device online", body=f"{device.model or 'Your device'} reconnected.")

    limits = limits_for(db, user)
    cutoff = now - timedelta(days=limits["history_days"])
    stale = db.scalars(
        select(MonitoringRecord).where(
            MonitoringRecord.device_id == device.id,
            MonitoringRecord.recorded_at < cutoff,
        )
    ).all()
    for row in stale:
        db.delete(row)
    db.commit()

    pending = db.scalar(select(Device.id).where(Device.user_id == user.id).limit(1))
    return SyncResult(
        server_time=now,
        device=_device_out(device, db),
        record_id=record.id,
        history_days=limits["history_days"],
        pending_notifications=1 if pending else 0,
    )


@router.get("/{device_id}", response_model=DeviceOut)
def device_detail(device_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> DeviceOut:
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found")
    if not can_view_device(db, user, device):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have access to this device")
    return _device_out(device, db)


@router.get("/{device_id}/history", response_model=list[MonitoringPoint])
def device_history(
    device_id: str,
    hours: int = Query(default=24, ge=1, le=720),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MonitoringRecord]:
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found")
    if not can_view_device(db, user, device):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have access to this device")
    limits = limits_for(db, user)
    max_hours = limits["history_days"] * 24
    cutoff = datetime.now(timezone.utc) - timedelta(hours=min(hours, max_hours))
    rows = db.scalars(
        select(MonitoringRecord)
        .where(MonitoringRecord.device_id == device.id, MonitoringRecord.recorded_at >= cutoff)
        .order_by(MonitoringRecord.recorded_at.desc())
        .limit(1000)
    ).all()
    return list(rows)


@router.post("/{device_id}/share/{viewer_id}", response_model=Message)
def share_device(
    device_id: str,
    viewer_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Message:
    device = db.get(Device, device_id)
    viewer = db.get(User, viewer_id)
    if device is None or viewer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device or user not found")
    if device.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the owner can share a device")
    if not (accepted_couple(db, user.id, viewer.id) or shared_family(db, user.id, viewer.id)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Connect as a couple or family first")
    link = db.scalar(select(DeviceConnection).where(DeviceConnection.device_id == device_id, DeviceConnection.viewer_id == viewer_id))
    if link is None:
        link = DeviceConnection(device_id=device_id, owner_id=user.id, viewer_id=viewer_id)
    link.status = "active"
    link.scope = "couple" if accepted_couple(db, user.id, viewer.id) else "family"
    db.add(link)
    db.commit()
    return Message(message="Device shared")


@router.delete("/{device_id}/share/{viewer_id}", response_model=Message)
def unshare_device(
    device_id: str,
    viewer_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Message:
    link = db.scalar(select(DeviceConnection).where(DeviceConnection.device_id == device_id, DeviceConnection.viewer_id == viewer_id))
    if link is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Share not found")
    if link.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the owner can revoke a share")
    link.status = "revoked"
    db.add(link)
    db.commit()
    return Message(message="Device share revoked")


@router.delete("/{device_id}", response_model=Message)
def delete_device(device_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Message:
    device = db.get(Device, device_id)
    if device is None or device.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found")
    db.delete(device)
    db.commit()
    return Message(message="Device removed")
