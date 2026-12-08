from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from fastapi import HTTPException, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    needs_rehash,
    refresh_token_expiry,
    verify_password,
)
from app.core.config import get_settings
from app.core.constants import MEMBERSHIP_NONE, PLAN_FREE, STATUS_ACTIVE
from app.models import EmailToken, Membership, RefreshToken, User, UserProfile
from app.models import Session as UserSession
from app.schemas.auth import TokenPair
from app.services.audit import log_activity
from app.services.membership_service import ensure_membership


def normalize_email(email: str) -> str:
    return email.strip().lower()


def find_user_by_login(db: Session, identifier: str) -> Optional[User]:
    value = identifier.strip()
    return db.scalar(
        select(User).where(
            or_(func.lower(User.email) == value.lower(), func.lower(User.username) == value.lower())
        )
    )


def register_user(db: Session, *, email: str, username: str, password: str, full_name: Optional[str]) -> User:
    email = normalize_email(email)
    username = username.strip()
    existing = db.scalar(
        select(User).where(
            or_(func.lower(User.email) == email, func.lower(User.username) == username.lower())
        )
    )
    if existing is not None:
        field = "email" if existing.email.lower() == email else "username"
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"This {field} is already registered")

    from app.auth.security import generate_public_id

    public_id = generate_public_id()
    while db.scalar(select(User).where(User.public_id == public_id)):
        public_id = generate_public_id()

    user = User(
        email=email,
        username=username,
        public_id=public_id,
        password_hash=hash_password(password),
        full_name=full_name.strip() if full_name else None,
        role="user",
        status=STATUS_ACTIVE,
        email_verified=False,
    )
    db.add(user)
    db.flush()
    db.add(UserProfile(user_id=user.id, notification_prefs=json.dumps({}), privacy_prefs=json.dumps({})))
    db.add(Membership(user_id=user.id, plan=PLAN_FREE, status=MEMBERSHIP_NONE))
    db.commit()
    db.refresh(user)
    return user


def issue_session(
    db: Session,
    *,
    user: User,
    request: Request,
    device_name: Optional[str] = None,
) -> Tuple[TokenPair, UserSession, str]:
    session = UserSession(
        user_id=user.id,
        device_name=(device_name or request.headers.get("x-device-name") or "ForgeLab Android")[:120],
        ip_address=(request.client.host if request.client else None),
        user_agent=(request.headers.get("user-agent") or "")[:255],
        last_seen_at=datetime.now(timezone.utc),
    )
    db.add(session)
    db.flush()
    access_token, expires_in = create_access_token(user_id=user.id, role=user.role, session_id=session.id)
    refresh_token = generate_refresh_token()
    db.add(
        RefreshToken(
            session_id=session.id,
            user_id=user.id,
            token_hash=hash_refresh_token(refresh_token),
            expires_at=refresh_token_expiry(),
        )
    )
    db.commit()
    db.refresh(session)
    return (
        TokenPair(access_token=access_token, refresh_token=refresh_token, expires_in=expires_in),
        session,
        refresh_token,
    )


def authenticate(db: Session, *, identifier: str, password: str) -> User:
    user = find_user_by_login(db, identifier)
    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    if user.status == "deleted":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account deleted")
    if user.status == "banned":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account banned")
    if user.status == "suspended":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account suspended")
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = datetime.now(timezone.utc)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def rotate_refresh_token(db: Session, *, raw_token: str) -> Tuple[TokenPair, UserSession]:
    token_hash = hash_refresh_token(raw_token)
    stored = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if stored is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    now = datetime.now(timezone.utc)
    expires = stored.expires_at if stored.expires_at.tzinfo else stored.expires_at.replace(tzinfo=timezone.utc)
    if stored.revoked_at is not None:
        # token reuse: revoke the whole session chain
        session = db.get(UserSession, stored.session_id)
        if session and session.revoked_at is None:
            session.revoked_at = now
            db.add(session)
            db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token already used")
    if expires <= now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired")

    session = db.get(UserSession, stored.session_id)
    if session is None or session.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session revoked")
    user = db.get(User, stored.user_id)
    if user is None or user.status in {"banned", "suspended", "deleted"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account unavailable")

    new_raw = generate_refresh_token()
    new_record = RefreshToken(
        session_id=session.id,
        user_id=user.id,
        token_hash=hash_refresh_token(new_raw),
        expires_at=refresh_token_expiry(),
    )
    db.add(new_record)
    db.flush()
    stored.revoked_at = now
    stored.replaced_by = new_record.id
    session.last_seen_at = now
    db.add_all([stored, session])
    db.commit()

    access_token, expires_in = create_access_token(user_id=user.id, role=user.role, session_id=session.id)
    return TokenPair(access_token=access_token, refresh_token=new_raw, expires_in=expires_in), session


def create_email_token(db: Session, *, user_id: str, purpose: str, hours: int = 24) -> str:
    raw = secrets.token_urlsafe(32)
    db.add(
        EmailToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=hashlib.sha256(raw.encode()).hexdigest(),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=hours),
        )
    )
    db.commit()
    return raw


def consume_email_token(db: Session, *, raw_token: str, purpose: str) -> EmailToken:
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    record = db.scalar(select(EmailToken).where(EmailToken.token_hash == token_hash, EmailToken.purpose == purpose))
    if record is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid token")
    now = datetime.now(timezone.utc)
    expires = record.expires_at if record.expires_at.tzinfo else record.expires_at.replace(tzinfo=timezone.utc)
    if record.used_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Token already used")
    if expires <= now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Token expired")
    record.used_at = now
    db.add(record)
    return record
