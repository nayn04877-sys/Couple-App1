# Security

- **Passwords:** Argon2id (t=3, m=64 MiB, p=2), rehash on login when parameters change. Never logged or returned.
- **Tokens:** HS256 JWT access token bound to a session id (`sid`), 30 min TTL; opaque refresh tokens stored as SHA-256 hashes, rotated on every use. Reuse revokes the session chain.
- **Authorization:** `require_admin` / `require_vip` dependencies, membership resolved server-side, scoped queries for couples/families.
- **Payments:** duplicate reference rejection, admin-only approval with transactional VIP grant, receipts stored outside the web root and served only to admins.
- **Uploads:** MIME allow-list + magic-byte verification, size cap, generated filenames, path traversal guard.
- **Abuse:** sliding-window rate limiting on login, sensitive actions and global traffic; structured activity/admin audit logging.
- **Privacy:** consent records for monitoring/usage/location, user-triggered revocation, data export, anonymising account deletion, no SMS/chat/call/mic/camera extraction, no stealth tracking.
- **Deployment:** set `SECRET_KEY`, `ENVIRONMENT=production`, `EXPOSE_DEV_TOKENS=false`, serve behind HTTPS, use PostgreSQL and a shared rate-limit store.
