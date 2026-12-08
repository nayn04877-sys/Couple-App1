from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models import Notification, User, UserProfile
from app.schemas.common import Message, Page
from app.schemas.notification import NotificationOut
from app.schemas.user import NotificationPrefs

router = APIRouter(prefix="/notifications", tags=["notifications"])

DEFAULT_PREFS = NotificationPrefs().model_dump()


@router.get("", response_model=Page[NotificationOut])
def list_notifications(
    unread_only: bool = False,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=30, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Page[NotificationOut]:
    query = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        query = query.where(Notification.read.is_(False))
    total = int(db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    rows = db.scalars(query.order_by(Notification.created_at.desc()).offset((page - 1) * size).limit(size)).all()
    return Page(
        items=[NotificationOut.model_validate(row) for row in rows],
        total=total,
        page=page,
        size=size,
        pages=max(1, (total + size - 1) // size),
    )


@router.get("/unread-count")
def unread_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    count = int(
        db.scalar(select(func.count(Notification.id)).where(Notification.user_id == user.id, Notification.read.is_(False))) or 0
    )
    return {"unread": count}


@router.post("/{notification_id}/read", response_model=Message)
def mark_read(notification_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Message:
    row = db.get(Notification, notification_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    row.read = True
    db.add(row)
    db.commit()
    return Message(message="Marked as read")


@router.post("/read-all", response_model=Message)
def mark_all_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Message:
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.read.is_(False))).all()
    for row in rows:
        row.read = True
        db.add(row)
    db.commit()
    return Message(message=f"Marked {len(rows)} notifications as read")


@router.delete("/{notification_id}", response_model=Message)
def delete_notification(notification_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Message:
    row = db.get(Notification, notification_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    db.delete(row)
    db.commit()
    return Message(message="Notification deleted")


@router.get("/preferences", response_model=NotificationPrefs)
def get_preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> NotificationPrefs:
    import json

    prefs = dict(DEFAULT_PREFS)
    if user.profile and user.profile.notification_prefs:
        try:
            prefs.update(json.loads(user.profile.notification_prefs))
        except json.JSONDecodeError:
            pass
    return NotificationPrefs(**{key: bool(value) for key, value in prefs.items() if key in DEFAULT_PREFS})


@router.put("/preferences", response_model=NotificationPrefs)
def set_preferences(
    payload: NotificationPrefs,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationPrefs:
    import json

    profile = user.profile or UserProfile(user_id=user.id)
    profile.notification_prefs = json.dumps(payload.model_dump())
    db.add(profile)
    db.commit()
    return payload
