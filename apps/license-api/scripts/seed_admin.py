#!/usr/bin/env python3
"""CLI utility to seed or reset an admin user account.

This is the supported way to create the first admin; POST /admin/auth/register
is disabled by default (ALLOW_ADMIN_REGISTER=false) precisely so that this path
is the only one.
"""

import argparse
import asyncio
import getpass
import os
import sys

# Add project root to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import select

from app.core.security import hash_password
from app.db.base import Base
from app.db.session import AsyncSessionLocal, engine
from app.models.models import AdminUser
from app.schemas.admin import MIN_PASSWORD_LENGTH

# Passwords that were previously shipped as the documented default.
WEAK_PASSWORDS = {"admin123456", "admin", "password", "123456", "changeme", "secret"}


async def seed_admin(username: str, password: str) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        stmt = select(AdminUser).where(AdminUser.username == username)
        result = await session.execute(stmt)
        admin = result.scalar_one_or_none()

        if admin:
            admin.password_hash = hash_password(password)
            await session.commit()
            print(f"Admin user '{username}' password successfully updated.")
        else:
            new_admin = AdminUser(
                username=username,
                password_hash=hash_password(password)
            )
            session.add(new_admin)
            await session.commit()
            print(f"Admin user '{username}' created successfully.")


def _read_password() -> str:
    """Prompt without echo. The old default was published in the docs, so
    requiring an explicit choice is the whole point."""
    try:
        password = getpass.getpass("Password: ")
        confirm = getpass.getpass("Confirm password: ")
    except (EOFError, KeyboardInterrupt):
        sys.exit("Aborted.")
    if password != confirm:
        sys.exit("Passwords do not match.")
    return password


def main():
    parser = argparse.ArgumentParser(description="Seed or reset admin user in License API database")
    parser.add_argument("--username", "-u", default="admin", help="Admin username (default: admin)")
    parser.add_argument(
        "--password",
        "-p",
        help="Admin password. Omit to be prompted without echo.",
    )
    args = parser.parse_args()

    password = args.password or _read_password()

    if len(password) < MIN_PASSWORD_LENGTH:
        sys.exit(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if password.lower() in WEAK_PASSWORDS:
        sys.exit("Refusing a well-known password. Choose something unique.")

    asyncio.run(seed_admin(args.username, password))


if __name__ == "__main__":
    main()
