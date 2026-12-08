from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

import jwt

from app.auth.security import decode_access_token
from app.core.constants import ROLE_ADMIN, STATUS_ACTIVE, STATUS_BANNED, STATUS_DELETED, STATUS_SUSPENDED
from app.database.session import get_db
from app.models import Session as UserSession
from app.models import User
from app.services.membership_service import is_vip

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    user: User
    session: UserSession


def _unauthorized(detail: str = "Not authenticated") -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def get_auth_context(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthContext:
    if credentials is None or not credentials.credentials:
        raise _unauthorized()
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise _unauthorized("Access token expired")
    except jwt.PyJWTError:
        raise _unauthorized("Invalid access token")

    user = db.get(User, payload.get("sub"))
    if user is None or user.status == STATUS_DELETED:
        raise _unauthorized("Account unavailable")
    if user.status == STATUS_BANNED:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is banned")
    if user.status == STATUS_SUSPENDED:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is suspended")

    user_session = db.get(UserSession, payload.get("sid"))
    if user_session is None or user_session.user_id != user.id:
        raise _unauthorized("Session not found")
    if user_session.revoked_at is not None:
        raise _unauthorized("Session revoked")

    user_session.last_seen_at = datetime.now(timezone.utc)
    db.add(user_session)
    db.commit()
    return AuthContext(user=user, session=user_session)


def get_current_user(ctx: AuthContext = Depends(get_auth_context)) -> User:
    return ctx.user


def require_admin(ctx: AuthContext = Depends(get_auth_context)) -> User:
    if ctx.user.role != ROLE_ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator access required")
    return ctx.user


def require_active(ctx: AuthContext = Depends(get_auth_context)) -> User:
    if ctx.user.status != STATUS_ACTIVE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is not active")
    return ctx.user


def require_vip(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    if not is_vip(db, user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="VIP membership required for this feature")
    return user
