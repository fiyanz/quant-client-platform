"""Single source of truth for "now" in UTC.

Every timestamp column in this project is a naive ``DateTime`` stored in UTC.
That is deliberate for now: changing the columns to ``timezone=True`` requires a
real Alembic migration, because ``create_all`` cannot ALTER an existing table,
and asyncpg rejects timezone-aware values for ``timestamp without time zone``
columns. Doing the column change without the migration would pass on SQLite and
break on PostgreSQL.

So ``utcnow()`` returns *naive UTC*, which is exactly what ``datetime.utcnow()``
used to return -- the difference is that it is not deprecated and there is one
place to flip when the schema migration lands.
"""

from datetime import UTC, datetime


def utcnow() -> datetime:
    """Current UTC time as a naive datetime (the storage format of this schema)."""
    return datetime.now(UTC).replace(tzinfo=None)


def to_epoch(value: datetime) -> int:
    """Epoch seconds for a naive-UTC datetime read back from the database.

    ``datetime.timestamp()`` on a *naive* value silently interprets it in the
    **local** timezone, which shifts the result by the server's UTC offset (7
    hours for WIB). Always route DB datetimes through this helper instead.
    """
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return int(value.timestamp())
