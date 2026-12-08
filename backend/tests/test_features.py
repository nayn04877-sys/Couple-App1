from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from conftest import PNG_1PX


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_free_membership_defaults(client, unique_suffix):
    payload = {"email": f"free{unique_suffix}@forgelab.dev", "username": f"free{unique_suffix}", "password": "FreePass123"}
    client.post("/api/v1/auth/register", json=payload)
    token = client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "FreePass123"}).json()["access_token"]
    membership = client.get("/api/v1/membership/me", headers=_auth(token)).json()
    assert membership["plan"] == "free"
    assert membership["is_vip"] is False
    assert "couple_connection" in membership["features"]
    assert "live_location" not in membership["features"]


def test_vip_grant_and_gated_feature(client, unique_suffix, admin_headers):
    payload = {"email": f"vip{unique_suffix}@forgelab.dev", "username": f"vip{unique_suffix}", "password": "VipPass123"}
    created = client.post("/api/v1/auth/register", json=payload).json()
    token = client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "VipPass123"}).json()["access_token"]
    headers = _auth(token)
    device = client.post("/api/v1/devices/register", json={"hardware_id": "HW-VIP-1", "model": "Pixel"}, headers=headers).json()
    blocked = client.get(f"/api/v1/monitoring/battery/analytics?device_id={device['id']}", headers=headers)
    assert blocked.status_code == 403
    granted = client.post(f"/api/v1/admin/users/{created['user_id']}/vip", json={"days": 30}, headers=admin_headers)
    assert granted.status_code == 200, granted.text
    assert granted.json()["is_vip"] is True
    membership = client.get("/api/v1/membership/me", headers=headers).json()
    assert membership["is_vip"] is True and "live_location" in membership["features"]
    analytics = client.get(f"/api/v1/monitoring/battery/analytics?device_id={device['id']}", headers=headers)
    assert analytics.status_code == 200


def test_admin_authorization_enforced(client, headers_a):
    assert client.get("/api/v1/admin/stats", headers=headers_a).status_code == 403
    assert client.post("/api/v1/admin/users/whatever/vip", json={"days": 1}, headers=headers_a).status_code == 403
    assert client.get("/api/v1/admin/stats").status_code == 401


def test_vip_expiration(client, unique_suffix, admin_headers):
    payload = {"email": f"expire{unique_suffix}@forgelab.dev", "username": f"expire{unique_suffix}", "password": "ExpirePass1"}
    created = client.post("/api/v1/auth/register", json=payload).json()
    token = client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "ExpirePass1"}).json()["access_token"]
    assert client.post(f"/api/v1/admin/users/{created['user_id']}/vip", json={"days": 1}, headers=admin_headers).status_code == 200
    from app.database.session import SessionLocal
    from app.models import Membership

    db = SessionLocal()
    row = db.query(Membership).filter(Membership.user_id == created["user_id"]).one()
    row.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
    db.add(row)
    db.commit()
    db.close()
    membership = client.get("/api/v1/membership/me", headers=_auth(token)).json()
    assert membership["is_vip"] is False
    assert membership["status"] == "expired"


def test_payment_submission_requires_receipt(client, headers_a):
    response = client.post(
        "/api/v1/payments",
        data={"plan_code": "vip-1m", "transaction_ref": "REF-NO-FILE"},
        headers=headers_a,
    )
    assert response.status_code == 422


def test_payment_approval_activates_vip(client, unique_suffix, admin_headers):
    payload = {"email": f"pay{unique_suffix}@forgelab.dev", "username": f"pay{unique_suffix}", "password": "PayPass123"}
    created = client.post("/api/v1/auth/register", json=payload).json()
    token = client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "PayPass123"}).json()["access_token"]
    headers = _auth(token)
    reference = f"TXN-{unique_suffix}"
    submitted = client.post(
        "/api/v1/payments",
        data={"plan_code": "vip-1m", "transaction_ref": reference},
        files={"receipt": ("receipt.png", PNG_1PX, "image/png")},
        headers=headers,
    )
    assert submitted.status_code == 201, submitted.text
    payment_id = submitted.json()["id"]
    duplicate = client.post(
        "/api/v1/payments",
        data={"plan_code": "vip-1m", "transaction_ref": reference},
        files={"receipt": ("receipt.png", PNG_1PX, "image/png")},
        headers=headers,
    )
    assert duplicate.status_code == 409
    pending = client.get("/api/v1/admin/payments?status=pending", headers=admin_headers).json()
    assert any(item["id"] == payment_id for item in pending["items"])
    approved = client.post(f"/api/v1/admin/payments/{payment_id}/approve", json={"admin_notes": "verified"}, headers=admin_headers)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    again = client.post(f"/api/v1/admin/payments/{payment_id}/approve", json={}, headers=admin_headers)
    assert again.status_code == 409
    assert client.get(f"/api/v1/admin/payments/{payment_id}/receipt", headers=admin_headers).status_code == 200
    membership = client.get("/api/v1/membership/me", headers=headers).json()
    assert membership["is_vip"] is True


def test_payment_rejection(client, unique_suffix, admin_headers):
    payload = {"email": f"reject{unique_suffix}@forgelab.dev", "username": f"reject{unique_suffix}", "password": "RejectPass1"}
    client.post("/api/v1/auth/register", json=payload)
    token = client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "RejectPass1"}).json()["access_token"]
    headers = _auth(token)
    submitted = client.post(
        "/api/v1/payments",
        data={"plan_code": "vip-3m", "transaction_ref": f"REJ-{unique_suffix}"},
        files={"receipt": ("receipt.png", PNG_1PX, "image/png")},
        headers=headers,
    ).json()
    rejected = client.post(f"/api/v1/admin/payments/{submitted['id']}/reject", json={"admin_notes": "unreadable receipt"}, headers=admin_headers)
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"
    assert client.get("/api/v1/membership/me", headers=headers).json()["is_vip"] is False


def test_activation_code(client, unique_suffix, admin_headers):
    created = client.post("/api/v1/admin/activation-codes", json={"days": 30, "count": 1}, headers=admin_headers)
    assert created.status_code == 201
    code = created.json()[0]["code"]
    payload = {"email": f"code{unique_suffix}@forgelab.dev", "username": f"code{unique_suffix}", "password": "CodePass123"}
    client.post("/api/v1/auth/register", json=payload)
    token = client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "CodePass123"}).json()["access_token"]
    activated = client.post("/api/v1/membership/activate", json={"code": code}, headers=_auth(token))
    assert activated.status_code == 200, activated.text
    assert activated.json()["is_vip"] is True
    reuse = client.post("/api/v1/membership/activate", json={"code": code}, headers=_auth(token))
    assert reuse.status_code == 400


def test_couple_connection_flow(client, unique_suffix):
    def make(index):
        payload = {"email": f"cpl{index}{unique_suffix}@forgelab.dev", "username": f"cpl{index}{unique_suffix}", "password": "CouplePass1"}
        client.post("/api/v1/auth/register", json=payload)
        return client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "CouplePass1"}).json()["access_token"]

    token_a, token_b = make("a"), make("b")
    invite = client.post("/api/v1/couples/invite", headers=_auth(token_a))
    assert invite.status_code == 200
    code = invite.json()["code"]
    request = client.post("/api/v1/couples/request", json={"code": code}, headers=_auth(token_b))
    assert request.status_code == 201, request.text
    connection_id = request.json()["id"]
    assert request.json()["status"] == "pending"
    accepted = client.post(f"/api/v1/couples/{connection_id}/accept", headers=_auth(token_a))
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"
    assert client.get("/api/v1/couples/me", headers=_auth(token_b)).json()[0]["status"] == "accepted"
    disconnected = client.post(f"/api/v1/couples/{connection_id}/disconnect", headers=_auth(token_b))
    assert disconnected.status_code == 200
    assert client.get("/api/v1/couples/me", headers=_auth(token_a)).json()[0]["status"] == "disconnected"


def test_family_permissions(client, unique_suffix):
    def make(index):
        payload = {"email": f"fam{index}{unique_suffix}@forgelab.dev", "username": f"fam{index}{unique_suffix}", "password": "FamilyPass1"}
        client.post("/api/v1/auth/register", json=payload)
        return client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "FamilyPass1"}).json()["access_token"]

    owner, outsider = make("o"), make("x")
    created = client.post("/api/v1/families", json={"name": "Forge Family"}, headers=_auth(owner))
    assert created.status_code == 201, created.text
    family_id = created.json()["id"]
    code = created.json()["invite_code"]
    assert client.get(f"/api/v1/families/{family_id}", headers=_auth(outsider)).status_code == 403
    joined = client.post("/api/v1/families/join", json={"code": code}, headers=_auth(outsider))
    assert joined.status_code == 200
    assert client.get(f"/api/v1/families/{family_id}/events", headers=_auth(outsider)).status_code == 403
    client.post(f"/api/v1/families/{family_id}/members/{client.get('/api/v1/users/me', headers=_auth(outsider)).json()['id']}/approve", headers=_auth(owner))
    assert client.get(f"/api/v1/families/{family_id}/events", headers=_auth(outsider)).status_code == 200
    second = client.post("/api/v1/families", json={"name": "Second family"}, headers=_auth(owner))
    assert second.status_code == 403


def test_device_sync_and_access_control(client, unique_suffix):
    def make(index):
        payload = {"email": f"dev{index}{unique_suffix}@forgelab.dev", "username": f"dev{index}{unique_suffix}", "password": "DevicePass1"}
        client.post("/api/v1/auth/register", json=payload)
        return client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "DevicePass1"}).json()["access_token"]

    owner, stranger = make("o"), make("s")
    synced = client.post(
        "/api/v1/devices/sync",
        json={"hardware_id": f"HW-{unique_suffix}", "battery_percent": 42, "charging": True, "network_type": "wifi", "wifi_connected": True},
        headers=_auth(owner),
    )
    assert synced.status_code == 200, synced.text
    device_id = synced.json()["device"]["id"]
    assert synced.json()["device"]["battery_percent"] == 42
    assert client.get(f"/api/v1/devices/{device_id}", headers=_auth(stranger)).status_code == 403
    assert client.get(f"/api/v1/devices/{device_id}", headers=_auth(owner)).status_code == 200
    history = client.get(f"/api/v1/devices/{device_id}/history", headers=_auth(owner)).json()
    assert len(history) >= 1


def test_usage_requires_consent(client, unique_suffix):
    payload = {"email": f"use{unique_suffix}@forgelab.dev", "username": f"use{unique_suffix}", "password": "UsagePass12"}
    client.post("/api/v1/auth/register", json=payload)
    token = client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "UsagePass12"}).json()["access_token"]
    headers = _auth(token)
    client.post("/api/v1/devices/register", json={"hardware_id": "HW-USAGE"}, headers=headers)
    body = {"hardware_id": "HW-USAGE", "entries": [{"package_name": "com.example.app", "app_label": "Example", "usage_seconds": 900, "usage_date": datetime.now(timezone.utc).date().isoformat()}]}
    assert client.post("/api/v1/monitoring/usage", json=body, headers=headers).status_code == 403
    assert client.post("/api/v1/monitoring/consent", json={"scope": "usage_stats", "granted": True}, headers=headers).status_code == 200
    assert client.post("/api/v1/monitoring/usage", json=body, headers=headers).status_code == 200
    summary = client.get("/api/v1/monitoring/usage/summary?days=7", headers=headers).json()
    assert summary["total_seconds"] >= 900


def test_location_consent_gates_sharing(client, unique_suffix):
    def make(index):
        payload = {"email": f"loc{index}{unique_suffix}@forgelab.dev", "username": f"loc{index}{unique_suffix}", "password": "LocationPass1"}
        client.post("/api/v1/auth/register", json=payload)
        return client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "LocationPass1"}).json()["access_token"]

    token = make("a")
    headers = _auth(token)
    ping = {"latitude": 16.8409, "longitude": 96.1735, "accuracy_m": 8}
    assert client.post("/api/v1/location/ping", json=ping, headers=headers).status_code == 403
    consent = client.post("/api/v1/location/consent", json={"granted": True, "retention_days": 7}, headers=headers)
    assert consent.status_code == 200
    assert client.post("/api/v1/location/ping", json=ping, headers=headers).status_code == 403
    assert client.get("/api/v1/location/consent", headers=headers).json()["consent_granted"] is True
    others = client.get("/api/v1/location/partners", headers=headers)
    assert others.status_code == 200


def test_gallery_upload_and_limits(client, unique_suffix):
    payload = {"email": f"gal{unique_suffix}@forgelab.dev", "username": f"gal{unique_suffix}", "password": "GalleryPass1"}
    client.post("/api/v1/auth/register", json=payload)
    token = client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "GalleryPass1"}).json()["access_token"]
    headers = _auth(token)
    uploaded = client.post(
        "/api/v1/gallery/photos",
        files={"file": ("photo.png", PNG_1PX, "image/png")},
        data={"album": "Trips", "caption": "First"},
        headers=headers,
    )
    assert uploaded.status_code == 201, uploaded.text
    photo_id = uploaded.json()["id"]
    assert client.get(f"/api/v1/gallery/photos/{photo_id}/download", headers=headers).status_code == 200
    assert client.get("/api/v1/gallery/albums", headers=headers).json() == ["Trips"]
    assert client.post(
        "/api/v1/gallery/photos",
        files={"file": ("bad.png", b"not an image", "image/png")},
        headers=headers,
    ).status_code == 415
    assert client.delete(f"/api/v1/gallery/photos/{photo_id}", headers=headers).status_code == 200


def test_reports_and_vip_export(client, unique_suffix, admin_headers):
    payload = {"email": f"rep{unique_suffix}@forgelab.dev", "username": f"rep{unique_suffix}", "password": "ReportPass1"}
    created = client.post("/api/v1/auth/register", json=payload).json()
    token = client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "ReportPass1"}).json()["access_token"]
    headers = _auth(token)
    summary = client.get("/api/v1/reports/summary?period=weekly", headers=headers)
    assert summary.status_code == 200
    assert summary.json()["limited"] is True
    assert client.get("/api/v1/reports/export?format=csv", headers=headers).status_code == 403
    client.post(f"/api/v1/admin/users/{created['user_id']}/vip", json={"days": 30}, headers=admin_headers)
    export = client.get("/api/v1/reports/export?format=csv", headers=headers)
    assert export.status_code == 200
    assert b"ForgeLab" in export.content
    pdf = client.get("/api/v1/reports/export?format=pdf", headers=headers)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_notifications_and_preferences(client, unique_suffix):
    payload = {"email": f"notif{unique_suffix}@forgelab.dev", "username": f"notif{unique_suffix}", "password": "NotifyPass1"}
    client.post("/api/v1/auth/register", json=payload)
    token = client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "NotifyPass1"}).json()["access_token"]
    headers = _auth(token)
    inbox = client.get("/api/v1/notifications", headers=headers)
    assert inbox.status_code == 200 and inbox.json()["total"] >= 1
    prefs = client.get("/api/v1/notifications/preferences", headers=headers).json()
    assert prefs["low_battery"] is True
    prefs["low_battery"] = False
    assert client.put("/api/v1/notifications/preferences", json=prefs, headers=headers).json()["low_battery"] is False
    assert client.post("/api/v1/notifications/read-all", headers=headers).status_code == 200
    assert client.get("/api/v1/notifications/unread-count", headers=headers).json()["unread"] == 0


def test_data_export_and_account_deletion(client, unique_suffix):
    payload = {"email": f"del{unique_suffix}@forgelab.dev", "username": f"del{unique_suffix}", "password": "DeletePass1"}
    client.post("/api/v1/auth/register", json=payload)
    token = client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "DeletePass1"}).json()["access_token"]
    headers = _auth(token)
    export = client.get("/api/v1/users/me/export", headers=headers)
    assert export.status_code == 200 and export.json()["account"]["email"] == payload["email"]
    assert client.delete("/api/v1/users/me", headers=headers).status_code == 200
    assert client.get("/api/v1/users/me", headers=headers).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email_or_username": payload["email"], "password": "DeletePass1"}).status_code == 401


def test_admin_user_management(client, unique_suffix, admin_headers):
    payload = {"email": f"adm{unique_suffix}@forgelab.dev", "username": f"adm{unique_suffix}", "password": "AdminPass123"}
    created = client.post("/api/v1/auth/register", json=payload).json()
    search = client.get(f"/api/v1/admin/users?q=adm{unique_suffix}", headers=admin_headers)
    assert search.status_code == 200 and search.json()["total"] == 1
    detail = client.get(f"/api/v1/admin/users/{created['user_id']}", headers=admin_headers)
    assert detail.status_code == 200
    assert client.post(f"/api/v1/admin/users/{created['user_id']}/status/suspend", json={"reason": "test"}, headers=admin_headers).status_code == 200
    assert client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "AdminPass123"}).status_code == 403
    client.post(f"/api/v1/admin/users/{created['user_id']}/status/reactivate", json={}, headers=admin_headers)
    assert client.post("/api/v1/auth/login", json={"email_or_username": payload["username"], "password": "AdminPass123"}).status_code == 200
    stats = client.get("/api/v1/admin/stats", headers=admin_headers)
    assert stats.status_code == 200 and stats.json()["total_users"] >= 1
    logs = client.get("/api/v1/admin/logs/admin", headers=admin_headers)
    assert logs.status_code == 200


def test_openapi_documentation_available(client):
    spec = client.get("/openapi.json")
    assert spec.status_code == 200
    data = spec.json()
    assert "/api/v1/auth/login" in data["paths"]
    assert "/api/v1/admin/stats" in data["paths"]
