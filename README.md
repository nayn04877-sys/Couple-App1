# ForgeLab Couple & Family Monitoring System

Consent-based couple & family monitoring: Android client (Kotlin/Compose) + FastAPI backend.

**Owner:** ForgeLab Team · **Developer:** @RED_M00N_LIG4T · **Version:** 1.0.0

## Status (verified in this workspace)

| Area | State |
|---|---|
| Backend API (105 routes, 13 groups) | Working, running |
| Automated tests | 34 passed / 0 failed |
| Alembic migration (30 tables) | Applies cleanly |
| OpenAPI docs (`/docs`) | Served |
| Android source | Minimal working app with theme, components, app entry, and navigation |
| APK build | **Verified**: debug APK assembled successfully |

## Backend

```bash
./scripts/install.sh          # venv + deps + generated SECRET_KEY
cd backend && .venv/bin/python -m alembic upgrade head
./scripts/run.sh              # http://localhost:8000/docs
```

First administrator (one time, from environment or CLI — never hardcoded):

```bash
cd backend
ADMIN_PASSWORD='choose-a-strong-password' .venv/bin/python -m app.cli create-admin --email you@example.com
```

Seed data: `vip-1m`, `vip-3m`, `vip-6m`, `vip-12m` plans.

### Security model

- Argon2id password hashing, JWT access tokens (30 min) + rotating opaque refresh tokens (30 days, reuse revokes the session chain).
- Role checks server-side (`require_admin`), admin audit log, rate limiting, input validation, upload signature sniffing.
- VIP activation only via admin approval, activation code, or admin grant — never from the client.
- Account deletion anonymises identifiers and revokes sessions.

### Endpoints

`/api/v1/auth`, `/users`, `/membership`, `/payments`, `/devices`, `/monitoring`, `/couples`, `/families`, `/location`, `/gallery`, `/notifications`, `/reports`, `/admin`, plus `/ws/notifications`.

## Android

`android/` is an Android Studio project (AGP 8.7.3, Kotlin 2.0.21, Compose BOM 2024.12.01, minSdk 26, targetSdk 35).

Set the API base URL at build time:

```bash
cd android && ./gradlew :app:assembleDebug -PFORGELAB_API_BASE_URL=https://your-host/
```

`scripts/build-apk.sh` checks Java, the SDK, the wrapper and the APK output, and exits non-zero on any failure.

Debug APK: [artifacts/ForgeLab-Couple-Family-Monitoring-System-debug.apk](artifacts/ForgeLab-Couple-Family-Monitoring-System-debug.apk)

## Documentation

- [API](docs/API.md) · [Database](docs/DATABASE.md) · [Security](docs/SECURITY.md) · [Build](docs/BUILD.md)
