from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select

from app.auth.security import hash_password
from app.core.config import get_settings
from app.core.constants import MEMBERSHIP_NONE, PLAN_FREE
from app.database.session import Base, SessionLocal, engine
from app.models import Membership, User, UserProfile, VipPlan

logger = logging.getLogger(__name__)

DEFAULT_PLANS = [
    ("vip-1m", "VIP 1 Month", 30, 5000, "Full VIP features for 30 days"),
    ("vip-3m", "VIP 3 Months", 90, 13000, "Save more with the quarterly plan"),
    ("vip-6m", "VIP 6 Months", 180, 24000, "Half-year VIP access"),
    ("vip-12m", "VIP 12 Months", 365, 40000, "Best value annual VIP access"),
]


def init_database() -> None:
    settings = get_settings()
    if settings.auto_create_tables:
        Base.metadata.create_all(bind=engine)
    if settings.seed_defaults:
        seed_plans()
        bootstrap_admin()


def seed_plans() -> None:
    db = SessionLocal()
    try:
        for index, (code, name, days, price, description) in enumerate(DEFAULT_PLANS):
            existing = db.scalar(select(VipPlan).where(VipPlan.code == code))
            if existing is None:
                db.add(
                    VipPlan(
                        code=code,
                        name=name,
                        days=days,
                        price_cents=price,
                        currency="MMK",
                        description=description,
                        sort_order=index,
                    )
                )
        db.commit()
    finally:
        db.close()


def bootstrap_admin() -> None:
    """Create the first admin only when credentials are supplied via environment."""
    settings = get_settings()
    if not settings.admin_email or not settings.admin_password:
        return
    db = SessionLocal()
    try:
        existing = db.scalar(select(User).where(User.role == "admin"))
        if existing is not None:
            return
        email = settings.admin_email.strip().lower()
        if db.scalar(select(User).where(User.email == email)) is not None:
            logger.warning("Admin bootstrap skipped: e-mail already registered as a normal user")
            return
        admin = User(
            email=email,
            username=settings.admin_username,
            public_id="FL-ADMIN1",
            password_hash=hash_password(settings.admin_password),
            full_name="ForgeLab Administrator",
            role="admin",
            status="active",
            email_verified=True,
        )
        db.add(admin)
        db.flush()
        db.add(UserProfile(user_id=admin.id))
        db.add(Membership(user_id=admin.id, plan=PLAN_FREE, status=MEMBERSHIP_NONE, notes="admin account"))
        db.commit()
        logger.info("Bootstrap administrator created: %s", email)
    finally:
        db.close()
