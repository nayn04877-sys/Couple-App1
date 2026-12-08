from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models import CoupleConnection, FamilyMember, SharedPhoto, User
from app.schemas.common import Message
from app.schemas.gallery import GalleryUsage, PhotoOut
from app.services.access import family_role
from app.services.membership_service import limits_for
from app.services.storage import ALLOWED_IMAGE_TYPES, resolve_path, save_upload

router = APIRouter(prefix="/gallery", tags=["gallery"])


def _validate_scope(db: Session, user: User, couple_id: str | None, family_id: str | None) -> None:
    if couple_id:
        couple = db.get(CoupleConnection, couple_id)
        if couple is None or couple.status != "accepted" or user.id not in {couple.requester_id, couple.partner_id}:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Active couple connection required")
    if family_id:
        if family_role(db, family_id, user.id) is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Active family membership required")


def _can_view(db: Session, user: User, photo: SharedPhoto) -> bool:
    if photo.owner_id == user.id:
        return True
    if photo.couple_id:
        couple = db.get(CoupleConnection, photo.couple_id)
        if couple and couple.status == "accepted" and user.id in {couple.requester_id, couple.partner_id}:
            return True
    if photo.family_id and family_role(db, photo.family_id, user.id):
        return True
    return False


@router.post("/photos", response_model=PhotoOut, status_code=status.HTTP_201_CREATED)
def upload_photo(
    file: UploadFile = File(...),
    album: str = Form(default="Shared", max_length=80),
    caption: str | None = Form(default=None, max_length=500),
    couple_id: str | None = Form(default=None),
    family_id: str | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SharedPhoto:
    _validate_scope(db, user, couple_id, family_id)
    limits = limits_for(db, user)
    count, usage = db.execute(
        select(func.count(SharedPhoto.id), func.coalesce(func.sum(SharedPhoto.size_bytes), 0)).where(SharedPhoto.owner_id == user.id)
    ).one()
    if int(count or 0) >= limits["photo_limit"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Photo limit reached for your membership")
    if int(usage or 0) >= limits["storage_bytes"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Storage limit reached for your membership")

    relative, size, mime = save_upload(file, subdir=f"photos/{user.id}", allowed=ALLOWED_IMAGE_TYPES)
    if int(usage or 0) + size > limits["storage_bytes"]:
        resolve_path(relative).unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Storage limit would be exceeded")
    photo = SharedPhoto(
        owner_id=user.id,
        couple_id=couple_id,
        family_id=family_id,
        album=album.strip() or "Shared",
        original_name=(file.filename or "photo.jpg")[:255],
        stored_name=relative,
        mime_type=mime,
        size_bytes=size,
        caption=caption,
    )
    db.add(photo)
    db.commit()
    db.refresh(photo)
    return photo


@router.get("/photos", response_model=list[PhotoOut])
def list_photos(
    couple_id: str | None = None,
    family_id: str | None = None,
    album: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SharedPhoto]:
    query = select(SharedPhoto)
    if couple_id:
        _validate_scope(db, user, couple_id, None)
        query = query.where(SharedPhoto.couple_id == couple_id)
    elif family_id:
        _validate_scope(db, user, None, family_id)
        query = query.where(SharedPhoto.family_id == family_id)
    else:
        query = query.where(SharedPhoto.owner_id == user.id)
    if album:
        query = query.where(SharedPhoto.album == album)
    return list(db.scalars(query.order_by(SharedPhoto.created_at.desc())).all())


@router.get("/photos/{photo_id}/download")
def download_photo(photo_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    photo = db.get(SharedPhoto, photo_id)
    if photo is None or not _can_view(db, user, photo):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found")
    target = resolve_path(photo.stored_name)
    if not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo file missing")
    return FileResponse(target, media_type=photo.mime_type, filename=photo.original_name)


@router.delete("/photos/{photo_id}", response_model=Message)
def delete_photo(photo_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Message:
    photo = db.get(SharedPhoto, photo_id)
    if photo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found")
    if photo.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the uploader can delete this photo")
    target = resolve_path(photo.stored_name)
    db.delete(photo)
    db.commit()
    target.unlink(missing_ok=True)
    return Message(message="Photo deleted")


@router.get("/usage", response_model=GalleryUsage)
def usage(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> GalleryUsage:
    limits = limits_for(db, user)
    count, total = db.execute(
        select(func.count(SharedPhoto.id), func.coalesce(func.sum(SharedPhoto.size_bytes), 0)).where(SharedPhoto.owner_id == user.id)
    ).one()
    return GalleryUsage(
        photo_count=int(count or 0),
        storage_bytes=int(total or 0),
        storage_limit_bytes=limits["storage_bytes"],
        photo_limit=limits["photo_limit"],
    )


@router.get("/albums", response_model=list[str])
def albums(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[str]:
    rows = db.scalars(select(SharedPhoto.album).where(SharedPhoto.owner_id == user.id).distinct().order_by(SharedPhoto.album)).all()
    return list(rows)
