#!/bin/sh
set -e

echo "=== License API Container Starting ==="

# Auto initialize / migrate database
echo "Initializing database schema if needed..."
python3 -c "
import asyncio
import os
import sys

sys.path.insert(0, '.')
from app.db.session import engine
from app.db.base import Base
import app.models.models

async def init_db():
    print('Connecting to database and verifying schema...')
    for attempt in range(1, 31):
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            print('Database schema is ready.')
            return
        except Exception as e:
            print(f'Attempt {attempt}/30: DB not ready yet ({e}). Waiting 2s...')
            await asyncio.sleep(2)
    print('Failed to connect to database after 30 attempts.')
    sys.exit(1)

asyncio.run(init_db())
"

echo "Database ready. Executing application command..."
exec "$@"
