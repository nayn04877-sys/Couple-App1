# Project notes

freecode reads this file before every change. Add anything it should always remember about this project.

## ForgeLab Couple & Family Monitoring System (v1.0.0)

- Owner/brand: ForgeLab Team · Developer: @RED_M00N_LIG4T · dark theme (midnight blue + neon cyan + deep purple).
- Layout: `backend/` (FastAPI + SQLAlchemy + Alembic, SQLite locally / PostgreSQL in production) and `android/` (Kotlin, Compose, MVVM, Hilt, Retrofit, Room).
- Backend venv: `backend/.venv` (uv-managed). Run: `backend/.venv/bin/python -m uvicorn app.main:app`.
- Tests: `cd backend && .venv/bin/pytest tests -q --junitxml=test-results/junit.xml` — 34 passing.
- Migrations: `backend/migrations/versions/d026fcce09d9_initial_schema.py` (30 tables).
- VIP is server-authoritative only (`app/services/membership_service.py`); the client never grants VIP.
- Monitoring is consent-gated: UsageStats consent + location consent records; no stealth tracking.
- The debug APK was verified successfully with JDK 21 and Android SDK 35.
- Android source has a minimal working entry and navigation screen; data layer, full DI, remaining screens and backend integration still need completion.
