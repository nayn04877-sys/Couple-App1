from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

TMP_ROOT = Path(tempfile.mkdtemp(prefix="forgelab-tests-"))
DB_PATH = TMP_ROOT / "test.db"
STORAGE_PATH = TMP_ROOT / "storage"

os.environ.update(
    {
        "ENVIRONMENT": "test",
        "DEBUG": "false",
        "SECRET_KEY": "test-secret-key-not-for-production-use-only",
        "DATABASE_URL": f"sqlite:///{DB_PATH}",
        "STORAGE_DIR": str(STORAGE_PATH),
        "AUTO_CREATE_TABLES": "true",
        "SEED_DEFAULTS": "true",
        "EXPOSE_DEV_TOKENS": "true",
        "RATE_LIMIT_ENABLED": "false",
        "ADMIN_EMAIL": "admin@forgelab.dev",
        "ADMIN_PASSWORD": "AdminPass123!",
        "ADMIN_USERNAME": "forgelab_admin",
        "MAX_UPLOAD_MB": "2",
        "FREE_HISTORY_DAYS": "7",
        "VIP_HISTORY_DAYS": "365",
    }
)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

PNG_1PX = bytes.fromhex(
    "89504e470d0a1a0a0000000d494844520000000100000001080600000"
    "01f15c4890000000a49444154789c6360000002000100ffff03000006000557bfabd40000000049454e44ae426082"
)


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def admin_token(client):
    response = client.post(
        "/api/v1/auth/login",
        json={"email_or_username": "admin@forgelab.dev", "password": "AdminPass123!"},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


@pytest.fixture(scope="session")
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


def _register(client: TestClient, index: int, password: str = "Passw0rd123"):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"user{index}@forgelab.dev",
            "username": f"user{index}",
            "password": password,
            "full_name": f"Test User {index}",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _login(client: TestClient, index: int, password: str = "Passw0rd123"):
    response = client.post(
        "/api/v1/auth/login",
        json={"email_or_username": f"user{index}", "password": password},
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture(scope="session")
def user_a(client):
    data = _register(client, 1)
    tokens = _login(client, 1)
    return {"id": data["user_id"], "public_id": data["public_id"], "email": data["email"], "token": tokens["access_token"], "refresh": tokens["refresh_token"]}


@pytest.fixture(scope="session")
def user_b(client):
    data = _register(client, 2)
    tokens = _login(client, 2)
    return {"id": data["user_id"], "public_id": data["public_id"], "email": data["email"], "token": tokens["access_token"], "refresh": tokens["refresh_token"]}


@pytest.fixture(scope="session")
def headers_a(user_a):
    return {"Authorization": f"Bearer {user_a['token']}"}


@pytest.fixture(scope="session")
def headers_b(user_b):
    return {"Authorization": f"Bearer {user_b['token']}"}


@pytest.fixture
def unique_suffix():
    import uuid

    return uuid.uuid4().hex[:8]


@pytest.fixture(scope="session")
def png_bytes():
    return PNG_1PX
