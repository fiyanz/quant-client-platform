#!/bin/sh
set -e

echo "=== License API Container Starting ==="

# Applies Alembic migrations, stamping the baseline for databases that predate
# Alembic being wired up. Replaces the previous Base.metadata.create_all() call,
# which could never alter an existing table. Idempotent: safe on every restart.
python3 scripts/migrate.py --wait 60

echo "Database ready. Executing application command..."
exec "$@"

