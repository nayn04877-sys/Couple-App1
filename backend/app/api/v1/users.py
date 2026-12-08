from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth.security import hash_password
from app.core.deps import AuthContext, get_auth_context, get_current_user
from app.database.session import get_db
from app.models import Device, Payment, SharedPhoto, User, UserProfile
from app.models import Session as UserSession
from app.schemas.common import Message
from app.schemas.user import PreferencesOut, PreferencesUpdate, UserDetail, UserOut, UserUpdate
from app.services.audit import log_activity
from app.services.storage import ALLOWED_IMAGE_TYPES, save_upload

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserDetail)
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.patch("/me", response_model=UserDetail)
def update_me(payload: UserUpdate, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)) -> User:
    user = ctx.user
    data = payload.model_dump(exclude_unset=True)
    for field in ("full_name", "avatar_url"):
        if field in data:
            setattr(user, field, data[field])
    profile_fields = {"bio", "phone", "country", "timezone"}
    if profile_fields & data.keys():
        profile = user.profile or UserProfile(user_id=user.id)
        for field in profile_fields:
            if field in data:
                setattr(profile, field, data[field])
        db.add(profile)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.get("/prefs", response_model=PreferencesOut)
def get_prefs(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> PreferencesOut:
    profile = user.profile
    def parse(value: str | None) -> dict:
        try:
            return json.loads(value or "{}")
        except json.JSONDecodeError:
            return {}
    return PreferencesOut(
        notifications=parse(profile.notification_prefs if profile else None),
        privacy=parse(profile.privacy_prefs if profile else None),
    )


@router.put("/prefs", response_model=PreferencesOut)
def update_prefs(
    payload: PreferencesUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PreferencesOut:
    notifications = payload.notifications
    privacy = payload.privacy
    profile = user.profile or UserProfile(user_id=user.id)
    if notifications is not None:
        merged = json.loads(profile.notification_prefs or "{}")
        merged.update({k: bool(v) for k, v in notifications.items() if isinstance(v, (bool, int))})
        profile.notification_prefs = json.dumps(merged)
    if privacy is not None:
        merged_p = json.loads(profile.privacy_prefs or "{}")
        merged_p.update({k: bool(v) for k, v in privacy.items() if isinstance(v, (bool, int))})
        profile.privacy_prefs = json.dumps(merged_p)
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return PreferencesOut(
        notifications=json.loads(profile.notification_prefs or "{}"),
        privacy=json.loads(profile.privacy_prefs or "{}"),
    )


@router.post("/me/avatar", response_model=UserOut)
def upload_avatar(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    relative, size, mime = save_upload(file, subdir=f"avatars/{user.id}", allowed=ALLOWED_IMAGE_TYPES)
    user.avatar_url = f"/api/v1/users/avatar/{relative}"
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.get("/avatar/{path:path}")
def get_avatar(path: str, _: User = Depends(get_current_user)):
    from fastapi.responses import FileResponse

    from app.services.storage import resolve_path

    target = resolve_path(path)
    if not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")
    return FileResponse(target)


@router.get("/lookup", response_model=UserOut)
def lookup(q: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> User:
    value = q.strip().lower()
    found = db.scalar(
        select(User).where(
            or_(func.lower(User.username) == value, func.lower(User.email) == value, User.public_id == q.strip().upper())
        )
    )
    if found is None or found.status == "deleted":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return found


@router.get("/me/export")
def export_my_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    devices = db.scalars(select(Device).where(Device.user_id == user.id)).all()
    payments = db.scalars(select(Payment).where(Payment.user_id == user.id)).all()
    photos = db.scalars(select(SharedPhoto).where(SharedPhoto.owner_id == user.id)).all()
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "account": {
            "id": user.id,
            "public_id": user.public_id,
            "email": user.email,
            "username": user.username,
            "full_name": user.full_name,
            "created_at": user.created_at.isoformat() if user.created_at else None,
            "status": user.status,
        },
        "devices": [{"id": d.id, "model": d.model, "last_sync_at": d.last_sync_at.isoformat() if d.last_sync_at else None} for d in devices],
        "payments": [{"id": p.id, "status": p.status, "amount_cents": p.amount_cents} for p in payments],
        "photos": [{"id": p.id, "album": p.album, "size_bytes": p.size_bytes} for p in photos],
    }


@router.delete("/me", response_model=Message)
def delete_me(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> Message:
    user = ctx.user
    now = datetime.now(timezone.utc)
    user.status = "deleted"
    user.deleted_at = now
    user.email = f"deleted+{user.id}@forgelab.invalid"
    user.username = f"deleted_{user.id[:8]}"
    user.password_hash = hash_password(f"deleted-{user.id}-{now.timestamp()}")
    user.email_verified = False
    db.add(user)
    for session in db.scalars(select(UserSession).where(UserSession.user_id == user.id)).all():
        session.revoked_at = session.revoked_at or now
        db.add(session)
    log_activity(db, user_id=user.id, action="account_deleted")
    db.commit()
    return Message(message="Account deleted. Personal identifiers were removed.")
