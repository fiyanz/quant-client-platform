"""Persisted runtime settings, with the environment as the seed value.

Precedence: a row in ``app_settings`` wins; otherwise the environment variable
supplies the default. This is what makes the kill switch survive a restart --
previously it was a mutation of the in-process ``Settings`` object, so flipping
it was undone by the next deploy.
"""

import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import AppSetting

KEY_GRACE_PERIOD_HOURS = "grace_period_hours"
KEY_KILL_SWITCH = "global_kill_switch"
KEY_TIMESTAMP_TOLERANCE = "timestamp_tolerance_seconds"
KEY_RATE_LIMIT_PER_MINUTE = "rate_limit_per_minute"

# The storage column is a plain string, so the type has to be restored on read.
# This map is authoritative: deriving the type from whatever default a caller
# happens to pass is how bool("false") became True and left the kill switch stuck
# on.
_VALUE_TYPES: dict[str, type] = {
    KEY_GRACE_PERIOD_HOURS: int,
    KEY_KILL_SWITCH: bool,
    KEY_TIMESTAMP_TOLERANCE: int,
    KEY_RATE_LIMIT_PER_MINUTE: int,
}

# The kill switch is read on every license validation, so the lookup is cached
# briefly. Five seconds keeps the emergency stop responsive while avoiding a
# database round trip on the hot path.
_CACHE_TTL_SECONDS = 5.0
_cache: dict[str, Any] = {}
_cache_loaded_at = 0.0


def _coerce(raw: str, kind: type) -> Any:
    if kind is bool:
        return raw.strip().lower() in {"1", "true", "yes", "on"}
    if kind is int:
        try:
            return int(raw)
        except (TypeError, ValueError):
            return None
    return raw


def _kind_for(key: str, default: Any) -> type:
    if key in _VALUE_TYPES:
        return _VALUE_TYPES[key]
    return bool if isinstance(default, bool) else int if isinstance(default, int) else str


async def load(session: AsyncSession) -> dict[str, Any]:
    """Read all overrides, refreshing the short-lived cache."""
    global _cache_loaded_at
    rows = await session.execute(select(AppSetting))
    parsed: dict[str, Any] = {}
    for row in rows.scalars():
        parsed[row.key] = _coerce(row.value, _kind_for(row.key, ""))
    _cache.clear()
    _cache.update(parsed)
    _cache_loaded_at = time.monotonic()
    return dict(parsed)


async def get_value(session: AsyncSession, key: str, default: Any) -> Any:
    """Effective value for ``key``: database override, else ``default``.

    An override that cannot be parsed is treated as absent, so a corrupt row
    falls back to the environment value instead of breaking the platform.
    """
    now = time.monotonic()
    if now - _cache_loaded_at > _CACHE_TTL_SECONDS:
        try:
            await load(session)
        except Exception:  # noqa: BLE001 - a settings read must never take the license endpoint down
            return default
    if key in _cache:
        value = _cache[key]
        if value is not None and value != "":
            return value
    return default


async def set_values(session: AsyncSession, values: dict[str, Any]) -> None:
    """Upsert overrides and refresh the cache immediately."""
    for key, value in values.items():
        stored = "true" if value is True else "false" if value is False else str(value)
        row = await session.get(AppSetting, key)
        if row is None:
            session.add(AppSetting(key=key, value=stored))
        else:
            row.value = stored
    await session.commit()
    await load(session)


def invalidate_cache() -> None:
    """Drop the cache. Intended for tests only."""
    global _cache_loaded_at
    _cache.clear()
    _cache_loaded_at = 0.0
