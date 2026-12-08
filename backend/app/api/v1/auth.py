from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import hash_password, hash_refresh_token, verify_password
from app.core.config import get_settings
from app.core.deps import AuthContext, get_auth_context, get_current_user
from app.core.rate_limit import client_ip, limit_login
from app.database.session import get_db
from app.models import RefreshToken, User
from app.models import Session as UserSession
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
    TokenPair,
    VerifyEmailRequest,
)
from app.schemas.common import Message
from app.schemas.user import SessionOut
from app.services.audit import log_activity
from app.services.auth_service import (
    authenticate,
    consume_email_token,
    create_email_token,
    issue_session,
    register_user,
    rotate_refresh_token,
)
from app.services.notification_service import notify

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)) -> RegisterResponse:
    settings = get_settings()
    user = register_user(
        db,
        email=payload.email,
        username=payload.username,
        password=payload.password,
        full_name=payload.full_name,
    )
    verification_token = create_email_token(db, user_id=user.id, purpose="verify_email", hours=48)
    log_activity(db, user_id=user.id, action="register", ip_address=client_ip(request))
    notify(
        db,
        user=user,
        type="security",
        title="Welcome to ForgeLab",
        body="Verify your e-mail address to secure your account.",
        push=False,
    )
    return RegisterResponse(
        user_id=user.id,
        email=user.email,
        username=user.username,
        public_id=user.public_id,
        email_verified=user.email_verified,
        verification_required=True,
        verification_token=verification_token if settings.expose_dev_tokens else None,
        message="Account created. Verify your e-mail to unlock all features.",
    )


@router.post("/verify-email", response_model=Message)
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)) -> Message:
    record = consume_email_token(db, raw_token=payload.token, purpose="verify_email")
    user = db.get(User, record.user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    user.email_verified = True
    db.add(user)
    db.commit()
    return Message(message="E-mail verified successfully")


@router.post("/login", response_model=TokenPair)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenPair:
    limit_login(request)
    user = authenticate(db, identifier=payload.email_or_username, password=payload.password)
    tokens, user_session, _ = issue_session(db, user=user, request=request, device_name=payload.device_name)
    log_activity(db, user_id=user.id, action="login", ip_address=client_ip(request), meta={"session_id": user_session.id})
    return tokens


@router.post("/refresh", response_model=TokenPair)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)) -> TokenPair:
    tokens, _ = rotate_refresh_token(db, raw_token=payload.refresh_token)
    return tokens


@router.post("/logout", response_model=Message)
def logout(
    ctx: AuthContext = Depends(get_auth_context),
    request: Request = None,  # type: ignore[assignment]
    db: Session = Depends(get_db),
) -> Message:
    now = datetime.now(timezone.utc)
    ctx.session.revoked_at = now
    db.add(ctx.session)
    for token in db.scalars(select(RefreshToken).where(RefreshToken.session_id == ctx.session.id)).all():
        if token.revoked_at is None:
            token.revoked_at = now
            db.add(token)
    db.commit()
    log_activity(db, user_id=ctx.user.id, action="logout", ip_address=client_ip(request) if request else None)
    return Message(message="Logged out")


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[UserSession]:
    rows = db.scalars(
        select(UserSession)
        .where(UserSession.user_id == ctx.user.id, UserSession.revoked_at.is_(None))
        .order_by(UserSession.created_at.desc())
    ).all()
    return list(rows)


@router.delete("/sessions/{session_id}", response_model=Message)
def revoke_session(
    session_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> Message:
    target = db.get(UserSession, session_id)
    if target is None or target.user_id != ctx.user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    target.revoked_at = datetime.now(timezone.utc)
    db.add(target)
    for token in db.scalars(select(RefreshToken).where(RefreshToken.session_id == target.id)).all():
        token.revoked_at = token.revoked_at or datetime.now(timezone.utc)
        db.add(token)
    db.commit()
    return Message(message="Session revoked")


@router.delete("/sessions", response_model=Message)
def revoke_all_sessions(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> Message:
    now = datetime.now(timezone.utc)
    rows = db.scalars(
        select(UserSession).where(UserSession.user_id == ctx.user.id, UserSession.revoked_at.is_(None))
    ).all()
    for row in rows:
        row.revoked_at = now
        db.add(row)
    tokens = db.scalars(select(RefreshToken).where(RefreshToken.user_id == ctx.user.id)).all()
    for token in tokens:
        token.revoked_at = token.revoked_at or now
        db.add(token)
    db.commit()
    return Message(message="All sessions revoked")


@router.post("/forgot-password", response_model=Message)
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)) -> Message:
    settings = get_settings()
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if user is not None and user.status != "deleted":
        raw = create_email_token(db, user_id=user.id, purpose="reset_password", hours=2)
        notify(
            db,
            user=user,
            type="security",
            title="Password reset requested",
            body="Use the reset token to choose a new password. Ignore this if it was not you.",
            push=False,
        )
        if settings.expose_dev_tokens:
            raise_dev_note = f" Reset token (development): {raw}"
            return Message(message="If the account exists a reset token has been issued." + raise_dev_note)
    return Message(message="If the account exists a reset token has been issued.")


@router.post("/reset-password", response_model=Message)
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)) -> Message:
    record = consume_email_token(db, raw_token=payload.token, purpose="reset_password")
    user = db.get(User, record.user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    user.password_hash = hash_password(payload.new_password)
    db.add(user)
    now = datetime.now(timezone.utc)
    for session in db.scalars(select(UserSession).where(UserSession.user_id == user.id)).all():
        if session.revoked_at is None:
            session.revoked_at = now
            db.add(session)
    for token in db.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id)).all():
        if token.revoked_at is None:
            token.revoked_at = now
            db.add(token)
    db.commit()
    notify(
        db,
        user=user,
        type="security",
        title="Password changed",
        body="Your password was reset and all sessions were signed out.",
        push=False,
    )
    return Message(message="Password updated. Please sign in again.")


@router.post("/change-password", response_model=Message)
def change_password(
    payload: ChangePasswordRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> Message:
    if not verify_password(payload.current_password, ctx.user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="New password must differ")
    ctx.user.password_hash = hash_password(payload.new_password)
    db.add(ctx.user)
    now = datetime.now(timezone.utc)
    for session in db.scalars(
        select(UserSession).where(
            UserSession.user_id == ctx.user.id,
            UserSession.id != ctx.session.id,
            UserSession.revoked_at.is_(None),
        )
    ).all():
        session.revoked_at = now
        db.add(session)
    db.commit()
    return Message(message="Password changed. Other sessions were signed out.")


@router.get("/login-history", response_model=list[SessionOut])
def login_history(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[UserSession]:
    rows = db.scalars(
        select(UserSession).where(UserSession.user_id == user.id).order_by(UserSession.created_at.desc()).limit(50)
    ).all()
    return list(rows)
