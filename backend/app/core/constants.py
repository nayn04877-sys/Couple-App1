from __future__ import annotations

# Account
ROLE_USER = "user"
ROLE_ADMIN = "admin"
ROLES = {ROLE_USER, ROLE_ADMIN}

STATUS_ACTIVE = "active"
STATUS_SUSPENDED = "suspended"
STATUS_BANNED = "banned"
STATUS_DELETED = "deleted"
ACCOUNT_STATUSES = {STATUS_ACTIVE, STATUS_SUSPENDED, STATUS_BANNED, STATUS_DELETED}

# Membership
PLAN_FREE = "free"
PLAN_VIP = "vip"
MEMBERSHIP_ACTIVE = "active"
MEMBERSHIP_EXPIRED = "expired"
MEMBERSHIP_SUSPENDED = "suspended"
MEMBERSHIP_NONE = "none"

# Payments
PAYMENT_PENDING = "pending"
PAYMENT_APPROVED = "approved"
PAYMENT_REJECTED = "rejected"
PAYMENT_EXPIRED = "expired"
PAYMENT_STATUSES = {PAYMENT_PENDING, PAYMENT_APPROVED, PAYMENT_REJECTED, PAYMENT_EXPIRED}

# Connections
CONN_PENDING = "pending"
CONN_ACCEPTED = "accepted"
CONN_REJECTED = "rejected"
CONN_DISCONNECTED = "disconnected"

FAMILY_ROLES = {"owner", "admin", "member"}
FAMILY_MEMBER_PENDING = "pending"
FAMILY_MEMBER_ACTIVE = "active"
FAMILY_MEMBER_REMOVED = "removed"

# Consent scopes
CONSENT_MONITORING = "monitoring"
CONSENT_USAGE_STATS = "usage_stats"
CONSENT_LOCATION = "location"
CONSENT_NOTIFICATIONS = "notifications"
CONSENT_SCOPES = {CONSENT_MONITORING, CONSENT_USAGE_STATS, CONSENT_LOCATION, CONSENT_NOTIFICATIONS}

FREE_FEATURES = [
    "couple_connection",
    "family_connection",
    "anniversary_countdown",
    "shared_notes",
    "shared_gallery",
    "battery_sharing",
    "charging_status",
    "basic_device_info",
    "basic_app_usage",
    "basic_notifications",
    "limited_activity_history",
    "basic_dashboard",
    "profile",
]

VIP_FEATURES = FREE_FEATURES + [
    "live_location",
    "location_history",
    "battery_analytics",
    "detailed_app_usage",
    "extended_history",
    "advanced_notifications",
    "multiple_family_connections",
    "extended_photo_storage",
    "pdf_export",
    "csv_export",
    "advanced_analytics",
    "priority_support",
    "extended_device_stats",
]

VIP_ONLY_FEATURES = set(VIP_FEATURES) - set(FREE_FEATURES)
