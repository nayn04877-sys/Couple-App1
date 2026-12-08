from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models import CoupleConnection, CoupleInvite, SharedNote, User
from app.schemas.common import Message
from app.schemas.couple import (
    CoupleConnectRequest,
    CoupleInviteOut,
    CoupleMember,
    CoupleOut,
    CoupleUpdate,
)
from app.services.notification_service import notify

router = APIRouter(prefix="/couples", tags=["couples"])


def _member(user: User) -> CoupleMember:
    return CoupleMember(id=user.id, username=user.username, public_id=user.public_id, avatar_url=user.avatar_url, status=user.status)


def _to_out(db: Session, connection: CoupleConnection, viewer_id: str) -> CoupleOut:
    requester = db.get(User, connection.requester_id)
    partner = db.get(User, connection.partner_id)
    data = CoupleOut.model_validate(connection)
    data.requester = _member(requester) if requester else None
    data.partner = _member(partner) if partner else None
    return data


def _my_connection(db: Session, user_id: str, connection_id: str) -> CoupleConnection:
    connection = db.get(CoupleConnection, connection_id)
    if connection is None or user_id not in {connection.requester_id, connection.partner_id}:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found")
    return connection


@router.post("/invite", response_model=CoupleInviteOut)
def create_invite(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> CoupleInviteOut:
    active = db.scalar(
        select(CoupleConnection).where(
            CoupleConnection.status == "accepted",
            (CoupleConnection.requester_id == user.id) | (CoupleConnection.partner_id == user.id),
        )
    )
    if active is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You already have an active couple connection")
    code = f"CPL{secrets.token_hex(3).upper()}"
    invite = CoupleInvite(
        code=code,
        inviter_id=user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=3),
    )
    db.add(invite)
    db.commit()
    db.refresh(invite)
    return CoupleInviteOut(code=invite.code, expires_at=invite.expires_at)


@router.post("/request", response_model=CoupleOut, status_code=status.HTTP_201_CREATED)
def send_request(payload: CoupleConnectRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> CoupleOut:
    invite = db.scalar(select(CoupleInvite).where(CoupleInvite.code == payload.code.strip().upper()))
    now = datetime.now(timezone.utc)
    if invite is None or invite.used:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invite code not found")
    expires = invite.expires_at if invite.expires_at.tzinfo else invite.expires_at.replace(tzinfo=timezone.utc)
    if expires <= now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invite code expired")
    if invite.inviter_id == user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot connect to yourself")

    existing = db.scalar(
        select(CoupleConnection).where(
            CoupleConnection.requester_id == invite.inviter_id,
            CoupleConnection.partner_id == user.id,
        )
    )
    if existing is None:
        existing = CoupleConnection(requester_id=invite.inviter_id, partner_id=user.id, status="pending")
        db.add(existing)
    else:
        existing.status = "pending"
    invite.used = True
    db.add(invite)
    db.commit()
    db.refresh(existing)

    inviter = db.get(User, invite.inviter_id)
    if inviter:
        notify(
            db,
            user=inviter,
            type="connection_request",
            title="New couple request",
            body=f"{user.username} wants to connect with you.",
            data={"connection_id": existing.id},
        )
    return _to_out(db, existing, user.id)


@router.get("/me", response_model=list[CoupleOut])
def my_connections(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[CoupleOut]:
    rows = db.scalars(
        select(CoupleConnection)
        .where((CoupleConnection.requester_id == user.id) | (CoupleConnection.partner_id == user.id))
        .order_by(CoupleConnection.created_at.desc())
    ).all()
    return [_to_out(db, row, user.id) for row in rows]


@router.post("/{connection_id}/accept", response_model=CoupleOut)
def accept(connection_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> CoupleOut:
    connection = _my_connection(db, user.id, connection_id)
    if connection.partner_id != user.id and connection.requester_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not part of this connection")
    if connection.status == "accepted":
        return _to_out(db, connection, user.id)
    if connection.status != "pending":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Connection is {connection.status}")
    connection.status = "accepted"
    connection.accepted_at = datetime.now(timezone.utc)
    db.add(connection)
    db.commit()
    db.refresh(connection)
    other_id = connection.partner_id if connection.requester_id == user.id else connection.requester_id
    other = db.get(User, other_id)
    if other:
        notify(db, user=other, type="connection_accepted", title="Couple connection accepted", body=f"{user.username} accepted your connection.")
    return _to_out(db, connection, user.id)


@router.post("/{connection_id}/reject", response_model=Message)
def reject(connection_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Message:
    connection = _my_connection(db, user.id, connection_id)
    if connection.status != "pending":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only pending requests can be rejected")
    connection.status = "rejected"
    db.add(connection)
    db.commit()
    return Message(message="Request rejected")


@router.post("/{connection_id}/disconnect", response_model=Message)
def disconnect(connection_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Message:
    connection = _my_connection(db, user.id, connection_id)
    if connection.status != "accepted":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Connection is not active")
    connection.status = "disconnected"
    connection.disconnected_at = datetime.now(timezone.utc)
    connection.disconnected_by = user.id
    db.add(connection)
    db.commit()
    other_id = connection.partner_id if connection.requester_id == user.id else connection.requester_id
    other = db.get(User, other_id)
    if other:
        notify(db, user=other, type="connection_accepted", title="Connection ended", body=f"{user.username} disconnected the couple link.")
    return Message(message="Disconnected")


@router.patch("/{connection_id}", response_model=CoupleOut)
def update_connection(
    connection_id: str,
    payload: CoupleUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CoupleOut:
    connection = _my_connection(db, user.id, connection_id)
    if connection.status != "accepted":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Connection is not active")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(connection, field, value)
    db.add(connection)
    db.commit()
    db.refresh(connection)
    return _to_out(db, connection, user.id)


@router.get("/{connection_id}/notes")
def list_notes(connection_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    connection = _my_connection(db, user.id, connection_id)
    if connection.status != "accepted":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Connection is not active")
    rows = db.scalars(
        select(SharedNote).where(SharedNote.couple_id == connection_id).order_by(SharedNote.created_at.desc())
    ).all()
    return [
        {
            "id": row.id,
            "owner_id": row.owner_id,
            "title": row.title,
            "body": row.body,
            "pinned": row.pinned,
            "created_at": row.created_at.isoformat(),
            "updated_at": row.updated_at.isoformat(),
        }
        for row in rows
    ]


@router.post("/{connection_id}/notes", status_code=status.HTTP_201_CREATED)
def create_note(
    connection_id: str,
    payload: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    connection = _my_connection(db, user.id, connection_id)
    if connection.status != "accepted":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Connection is not active")
    title = str(payload.get("title", "")).strip()[:160]
    body = str(payload.get("body", ""))[:5000]
    if not title:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Title is required")
    note = SharedNote(owner_id=user.id, couple_id=connection_id, title=title, body=body, pinned=bool(payload.get("pinned")))
    db.add(note)
    db.commit()
    db.refresh(note)
    return {"id": note.id, "title": note.title, "body": note.body, "pinned": note.pinned, "owner_id": note.owner_id}


@router.delete("/{connection_id}/notes/{note_id}", response_model=Message)
def delete_note(
    connection_id: str,
    note_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Message:
    _my_connection(db, user.id, connection_id)
    note = db.get(SharedNote, note_id)
    if note is None or note.couple_id != connection_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")
    if note.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the author can delete this note")
    db.delete(note)
    db.commit()
    return Message(message="Note deleted")
