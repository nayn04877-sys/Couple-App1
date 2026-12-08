from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Notification, User
from app.services.realtime import manager

logger = logging.getLogger(__name__)


def _prefs(user: User) -> Dict[str, Any]:
    if user.profile and user.profile.notification_prefs:
        try:
            return json.loads(user.profile.notification_prefs)
        except json.JSONDecodeError:
            return {}
    return {}


PREF_BY_TYPE = {
    "connection_request": "connection_requests",
    "connection_accepted": "connection_accepted",
    "low_battery": "low_battery",
    "charging": "charging",
    "device_online": "device_online",
    "device_offline": "device_offline",
    "anniversary": "anniversary",
    "payment": "payment_updates",
    "vip_expiry": "vip_expiry",
    "security": "security_alerts",
    "family_activity": "family_activity",
}


def notify(
    db: Session,
    *,
    user: User,
    type: str,
    title: str,
    body: str,
    data: Optional[Dict[str, Any]] = None,
    push: bool = True,
) -> Optional[Notification]:
    """Persist an in-app notification and try a realtime + FCM push.

    FCM is only attempted when credentials are configured; otherwise the
    notification stays in the in-app inbox (no fake delivery claims).
    """
    pref_key = PREF_BY_TYPE.get(type)
    prefs = _prefs(user)
    if pref_key and prefs.get(pref_key) is False:
        return None

    record = Notification(
        user_id=user.id,
        type=type,
        title=title,
        body=body,
        data=json.dumps(data or {}),
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    payload = {
        "id": record.id,
        "type": type,
        "title": title,
        "body": body,
        "data": data or {},
    }
    _schedule_realtime(user.id, payload)

    if push:
        send_fcm(db, user=user, title=title, body=body, data=data or {})
    return record


def _schedule_realtime(user_id: str, payload: Dict[str, Any]) -> None:
    import asyncio

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    loop.create_task(manager.send_to_user(user_id, {"event": "notification", **payload}))


def send_fcm(db: Session, *, user: User, title: str, body: str, data: Dict[str, Any]) -> bool:
    """Send an FCM HTTP v1 message when a service account is configured.

    Returns True only when a push was actually accepted by the provider.
    """
    settings = get_settings()
    if not settings.fcm_project_id or not settings.fcm_service_account_json:
        return False
    try:  # pragma: no cover - requires external credentials
        import google.auth.transport.requests
        import requests
        from google.oauth2 import service_account

        from app.models import Device

        token_row = (
            db.query(Device.fcm_token)
            .filter(Device.user_id == user.id, Device.fcm_token.isnot(None))
            .order_by(Device.last_sync_at.desc())
            .first()
        )
        if not token_row or not token_row[0]:
            return False
        creds = service_account.Credentials.from_service_account_file(
            settings.fcm_service_account_json,
            scopes=["https://www.googleapis.com/auth/firebase.messaging"],
        )
        creds.refresh(google.auth.transport.requests.Request())
        response = requests.post(
            f"https://fcm.googleapis.com/v1/projects/{settings.fcm_project_id}/messages:send",
            headers={"Authorization": f"Bearer {creds.token}"},
            json={
                "message": {
                    "token": token_row[0],
                    "notification": {"title": title, "body": body},
                    "data": {k: str(v) for k, v in data.items()},
                }
            },
            timeout=10,
        )
        if response.status_code >= 300:
            logger.warning("FCM rejected push: %s %s", response.status_code, response.text[:200])
            return False
        return True
    except Exception as exc:  # pragma: no cover
        logger.warning("FCM push failed: %s", exc)
        return False
