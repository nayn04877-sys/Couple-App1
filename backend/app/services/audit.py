from __future__ import annotations

import json
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models import ActivityLog, AdminLog


def log_activity(
    db: Session,
    *,
    user_id: Optional[str],
    action: str,
    ip_address: Optional[str] = None,
    meta: Optional[Dict[str, Any]] = None,
) -> ActivityLog:
    entry = ActivityLog(user_id=user_id, action=action, ip_address=ip_address, meta=json.dumps(meta or {}))
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def log_admin(
    db: Session,
    *,
    admin_id: str,
    action: str,
    target_user_id: Optional[str] = None,
    detail: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
) -> AdminLog:
    entry = AdminLog(
        admin_id=admin_id,
        action=action,
        target_user_id=target_user_id,
        detail=json.dumps(detail or {}),
        ip_address=ip_address,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
