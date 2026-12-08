"""Administrative CLI: provision the first administrator or reset a password.

Usage:
    python -m app.cli create-admin --email admin@example.com --username forgelab_admin
    python -m app.cli set-password --email admin@example.com
Passwords are read from the ADMIN_PASSWORD environment variable or prompted with
getpass. They are never accepted as a command line argument to avoid shell history leaks.
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys

from sqlalchemy import select

from app.auth.security import hash_password
from app.core.bootstrap import init_database
from app.database.session import SessionLocal
from app.models import Membership, User, UserProfile


def _password() -> str:
    value = os.environ.get("ADMIN_PASSWORD")
    if value:
        return value
    first = getpass.getpass("Password: ")
    second = getpass.getpass("Confirm password: ")
    if first != second:
        sys.exit("Passwords do not match")
    if len(first) < 10:
        sys.exit("Password must be at least 10 characters")
    return first


def create_admin(email: str, username: str) -> None:
    init_database()
    db = SessionLocal()
    try:
        if db.scalar(select(User).where(User.role == "admin")):
            sys.exit("An administrator already exists")
        if db.scalar(select(User).where(User.email == email.lower())):
            sys.exit("E-mail already registered")
        user = User(
            email=email.lower(),
            username=username,
            public_id="FL-ADMIN1",
            password_hash=hash_password(_password()),
            full_name="ForgeLab Administrator",
            role="admin",
            status="active",
            email_verified=True,
        )
        db.add(user)
        db.flush()
        db.add(UserProfile(user_id=user.id))
        db.add(Membership(user_id=user.id, plan="free", status="none", notes="admin account"))
        db.commit()
        print(f"Administrator created: {user.email} ({user.id})")
    finally:
        db.close()


def set_password(email: str) -> None:
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email.lower()))
        if user is None:
            sys.exit("User not found")
        user.password_hash = hash_password(_password())
        db.add(user)
        db.commit()
        print("Password updated")
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="ForgeLab backend administration")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create-admin")
    create.add_argument("--email", required=True)
    create.add_argument("--username", default="forgelab_admin")
    reset = sub.add_parser("set-password")
    reset.add_argument("--email", required=True)
    args = parser.parse_args()
    if args.command == "create-admin":
        create_admin(args.email, args.username)
    else:
        set_password(args.email)


if __name__ == "__main__":
    main()
