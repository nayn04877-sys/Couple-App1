from __future__ import annotations

import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models import FamilyEvent, FamilyGroup, FamilyMember, SharedNote, User
from app.schemas.common import Message
from app.schemas.family import (
    FamilyCreate,
    FamilyEventCreate,
    FamilyEventOut,
    FamilyJoin,
    FamilyMemberOut,
    FamilyOut,
    FamilyRoleUpdate,
)
from app.services.access import family_role
from app.services.membership_service import limits_for
from app.services.notification_service import notify

router = APIRouter(prefix="/families", tags=["families"])


def _members(db: Session, family_id: str) -> list[FamilyMemberOut]:
    rows = db.execute(
        select(FamilyMember, User).join(User, User.id == FamilyMember.user_id).where(FamilyMember.family_id == family_id)
    ).all()
    return [
        FamilyMemberOut(
            id=member.id,
            user_id=member.user_id,
            username=user.username,
            public_id=user.public_id,
            role=member.role,
            status=member.status,
            joined_at=member.joined_at,
        )
        for member, user in rows
        if member.status != "removed"
    ]


def _to_out(db: Session, family: FamilyGroup, viewer_id: str) -> FamilyOut:
    return FamilyOut(
        id=family.id,
        name=family.name,
        description=family.description,
        invite_code=family.invite_code,
        owner_id=family.owner_id,
        anniversary_date=family.anniversary_date,
        created_at=family.created_at,
        members=_members(db, family.id),
        my_role=family_role(db, family.id, viewer_id),
    )


def _require_role(db: Session, family_id: str, user_id: str, roles: set[str]) -> str:
    role = family_role(db, family_id, user_id)
    if role is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You are not an active member of this family")
    if role not in roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient family permissions")
    return role


@router.post("", response_model=FamilyOut, status_code=status.HTTP_201_CREATED)
def create_family(payload: FamilyCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> FamilyOut:
    limits = limits_for(db, user)
    owned = int(
        db.scalar(select(func.count(FamilyGroup.id)).where(FamilyGroup.owner_id == user.id)) or 0
    )
    if owned >= limits["max_families"]:
        detail = "FREE membership allows one family group. Upgrade to VIP for more." if not limits["vip"] else "Family group limit reached."
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
    code = f"FAM{secrets.token_hex(3).upper()}"
    family = FamilyGroup(
        name=payload.name.strip(),
        owner_id=user.id,
        invite_code=code,
        description=payload.description,
        anniversary_date=payload.anniversary_date,
    )
    db.add(family)
    db.flush()
    db.add(FamilyMember(family_id=family.id, user_id=user.id, role="owner", status="active", joined_at=datetime.now(timezone.utc)))
    db.commit()
    db.refresh(family)
    return _to_out(db, family, user.id)


@router.get("", response_model=list[FamilyOut])
def my_families(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[FamilyOut]:
    family_ids = db.scalars(
        select(FamilyMember.family_id).where(FamilyMember.user_id == user.id, FamilyMember.status != "removed")
    ).all()
    if not family_ids:
        return []
    families = db.scalars(select(FamilyGroup).where(FamilyGroup.id.in_(family_ids)).order_by(FamilyGroup.created_at)).all()
    return [_to_out(db, family, user.id) for family in families]


@router.post("/join", response_model=FamilyOut)
def join_family(payload: FamilyJoin, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> FamilyOut:
    family = db.scalar(select(FamilyGroup).where(FamilyGroup.invite_code == payload.code.strip().upper()))
    if family is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Family invite code not found")
    existing = db.scalar(
        select(FamilyMember).where(FamilyMember.family_id == family.id, FamilyMember.user_id == user.id)
    )
    if existing is not None and existing.status in {"active", "pending"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You already have a pending or active membership")
    if existing is None:
        existing = FamilyMember(family_id=family.id, user_id=user.id)
    existing.role = "member"
    existing.status = "pending"
    db.add(existing)
    db.commit()
    owner = db.get(User, family.owner_id)
    if owner:
        notify(
            db,
            user=owner,
            type="family_activity",
            title="Family join request",
            body=f"{user.username} asked to join {family.name}.",
            data={"family_id": family.id},
        )
    return _to_out(db, family, user.id)


@router.get("/{family_id}", response_model=FamilyOut)
def family_detail(family_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> FamilyOut:
    family = db.get(FamilyGroup, family_id)
    if family is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Family not found")
    membership = db.scalar(select(FamilyMember).where(FamilyMember.family_id == family_id, FamilyMember.user_id == user.id))
    if membership is None or membership.status == "removed":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not belong to this family")
    return _to_out(db, family, user.id)


@router.patch("/{family_id}", response_model=FamilyOut)
def update_family(
    family_id: str,
    payload: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyOut:
    family = db.get(FamilyGroup, family_id)
    if family is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Family not found")
    _require_role(db, family_id, user.id, {"owner", "admin"})
    if "name" in payload and str(payload["name"]).strip():
        family.name = str(payload["name"]).strip()[:120]
    if "description" in payload:
        family.description = str(payload["description"])[:500]
    if "anniversary_date" in payload and payload["anniversary_date"]:
        from datetime import date as date_cls

        family.anniversary_date = date_cls.fromisoformat(str(payload["anniversary_date"]))
    db.add(family)
    db.commit()
    db.refresh(family)
    return _to_out(db, family, user.id)


@router.delete("/{family_id}", response_model=Message)
def delete_family(family_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Message:
    family = db.get(FamilyGroup, family_id)
    if family is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Family not found")
    if family.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the owner can delete this family")
    db.delete(family)
    db.commit()
    return Message(message="Family deleted")


@router.post("/{family_id}/members/{member_user_id}/approve", response_model=FamilyOut)
def approve_member(
    family_id: str,
    member_user_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyOut:
    _require_role(db, family_id, user.id, {"owner", "admin"})
    member = db.scalar(select(FamilyMember).where(FamilyMember.family_id == family_id, FamilyMember.user_id == member_user_id))
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Join request not found")
    member.status = "active"
    member.joined_at = datetime.now(timezone.utc)
    db.add(member)
    db.commit()
    family = db.get(FamilyGroup, family_id)
    target = db.get(User, member_user_id)
    if target and family:
        notify(db, user=target, type="family_activity", title="Family request approved", body=f"You are now a member of {family.name}.")
    return _to_out(db, family, user.id)  # type: ignore[arg-type]


@router.patch("/{family_id}/members/{member_user_id}", response_model=FamilyOut)
def set_member_role(
    family_id: str,
    member_user_id: str,
    payload: FamilyRoleUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyOut:
    _require_role(db, family_id, user.id, {"owner"})
    member = db.scalar(select(FamilyMember).where(FamilyMember.family_id == family_id, FamilyMember.user_id == member_user_id))
    if member is None or member.status == "removed":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    member.role = payload.role
    db.add(member)
    db.commit()
    return _to_out(db, db.get(FamilyGroup, family_id), user.id)  # type: ignore[arg-type]


@router.delete("/{family_id}/members/{member_user_id}", response_model=Message)
def remove_member(
    family_id: str,
    member_user_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Message:
    family = db.get(FamilyGroup, family_id)
    if family is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Family not found")
    actor_role = family_role(db, family_id, user.id)
    if actor_role not in {"owner", "admin"} and user.id != member_user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
    if member_user_id == family.owner_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The owner cannot be removed")
    member = db.scalar(select(FamilyMember).where(FamilyMember.family_id == family_id, FamilyMember.user_id == member_user_id))
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    member.status = "removed"
    db.add(member)
    db.commit()
    return Message(message="Member removed")


@router.get("/{family_id}/events", response_model=list[FamilyEventOut])
def list_events(family_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[FamilyEvent]:
    _require_role(db, family_id, user.id, {"owner", "admin", "member"})
    return list(
        db.scalars(select(FamilyEvent).where(FamilyEvent.family_id == family_id).order_by(FamilyEvent.event_date)).all()
    )


@router.post("/{family_id}/events", response_model=FamilyEventOut, status_code=status.HTTP_201_CREATED)
def create_event(
    family_id: str,
    payload: FamilyEventCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyEvent:
    _require_role(db, family_id, user.id, {"owner", "admin", "member"})
    event = FamilyEvent(
        family_id=family_id,
        created_by=user.id,
        title=payload.title,
        event_date=payload.event_date,
        note=payload.note,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


@router.get("/{family_id}/notes", response_model=list[dict])
def family_notes(family_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    _require_role(db, family_id, user.id, {"owner", "admin", "member"})
    rows = db.scalars(select(SharedNote).where(SharedNote.family_id == family_id).order_by(SharedNote.created_at.desc())).all()
    return [
        {"id": row.id, "owner_id": row.owner_id, "title": row.title, "body": row.body, "pinned": row.pinned}
        for row in rows
    ]


@router.post("/{family_id}/notes", status_code=status.HTTP_201_CREATED)
def create_family_note(
    family_id: str,
    payload: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _require_role(db, family_id, user.id, {"owner", "admin", "member"})
    title = str(payload.get("title", "")).strip()[:160]
    if not title:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Title is required")
    note = SharedNote(
        owner_id=user.id,
        family_id=family_id,
        title=title,
        body=str(payload.get("body", ""))[:5000],
        pinned=bool(payload.get("pinned")),
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return {"id": note.id, "title": note.title, "body": note.body, "pinned": note.pinned}
