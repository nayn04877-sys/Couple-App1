# API Reference

Base URL: `/api/v1` · Interactive docs: `/docs` · Schema: `/openapi.json`

| Group | Key endpoints |
|---|---|
| auth | `POST /auth/register`, `/login`, `/refresh`, `/logout`, `/verify-email`, `/forgot-password`, `/reset-password`, `/change-password`, `GET /auth/sessions` |
| users | `GET/PATCH /users/me`, `GET/PUT /users/prefs`, `POST /users/me/avatar`, `GET /users/me/export`, `DELETE /users/me` |
| membership | `GET /membership/me`, `/plans`, `/history`, `POST /membership/activate` |
| payments | `GET /payments/instructions`, `POST /payments` (multipart), `GET /payments/me` |
| devices | `POST /devices/register`, `/devices/sync`, `GET /devices/{id}`, `/history` |
| monitoring | `GET/POST /monitoring/consent`, `POST /monitoring/usage`, `GET /monitoring/usage/summary`, `/battery/analytics` (VIP), `/dashboard` |
| couples | `POST /couples/invite`, `/request`, `/accept`, `/reject`, `/disconnect`, notes |
| families | `POST /families`, `/join`, events, notes, member approve/remove |
| location | `GET/POST /location/consent`, `/share`, `POST /ping`, `GET /live/{id}`, `/history/{id}` (VIP) |
| gallery | `POST/GET /gallery/photos`, `GET /photos/{id}/download`, `/usage`, `/albums` |
| notifications | `GET /notifications`, `/unread-count`, `/preferences` |
| reports | `GET /reports/summary`, `/export?format=csv|pdf` (VIP) |
| admin | users, VIP grant/revoke/suspend, status actions, payments approve/reject, activation codes, stats, logs, settings |
| realtime | `WS /ws/notifications?token=<access_token>` |

Errors: `{"detail": "..."}`; validation adds `errors`. Pagination uses `page`, `size`, `total`, `pages`.
