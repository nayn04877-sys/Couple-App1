# Database

SQLAlchemy 2.0 models, Alembic revision `d026fcce09d9` (30 tables). SQLite for local dev, PostgreSQL via `DATABASE_URL=postgresql+psycopg://...`.

Core tables: `users`, `user_profiles`, `sessions`, `refresh_tokens`, `email_tokens`, `memberships`, `membership_events`, `vip_plans`, `payments`, `activation_codes`.

Monitoring: `devices`, `device_connections`, `monitoring_records`, `app_usage_records`, `location_consents`, `location_shares`, `location_records`, `consent_records`.

Social: `couple_invites`, `couple_connections`, `family_groups`, `family_members`, `family_events`, `shared_notes`, `shared_photos`.

Ops: `notifications`, `activity_logs`, `admin_logs`, `app_settings`.

All tables use UUID string PKs, `created_at`/`updated_at`, foreign keys with `ON DELETE CASCADE`, and indexes on lookup/filter columns. Retention: history pruning on device sync, location retention per consent record.
