#!/usr/bin/env python3
"""CLI utility to seed or reset an admin user account."""

import argparse
import asyncio
import os
import sys

# Add project root to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import select

from app.core.security import hash_password
from app.db.base import Base
from app.db.session import AsyncSessionLocal, engine
from app.models.models import AdminUser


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


def main():
    parser = argparse.ArgumentParser(description="Seed or reset admin user in License API database")
    parser.add_argument("--username", "-u", default="admin", help="Admin username (default: admin)")
    parser.add_argument("--password", "-p", default="admin123456", help="Admin password (default: admin123456)")
    args = parser.parse_args()

    asyncio.run(seed_admin(args.username, args.password))


if __name__ == "__main__":
    main()
