"""Progressive lockout for the admin login endpoint.

Two independent budgets are tracked:

* per ``(ip, username)`` -- stops one source grinding against one account
* per ``ip``              -- stops one source spraying many usernames

Every rejection path returns the same ``Invalid credentials``/``429`` shape, so
this does not become an oracle for guessing which usernames exist.

Scope: process-local, same caveat as ``app/services/nonce_store.py``. Behind a
multi-worker or multi-replica deployment each process keeps its own counters,
which weakens the limits; move this to Redis when scaling out.
"""

import time
from threading import Lock

from app.core.config import settings

# Drop bookkeeping entries for keys that have not failed within this window.
_RETENTION_SECONDS = 3600
_MAX_TRACKED_KEYS = 50_000


class _ThrottleState:
    __slots__ = ("failures", "last_failure", "locked_until")

    def __init__(self) -> None:
        self.failures = 0
        self.locked_until = 0.0
        self.last_failure = 0.0

    def lockout_remaining(self, now: float) -> int:
        return max(0, round(self.locked_until - now))


_by_account: dict[tuple[str, str], _ThrottleState] = {}
_by_ip: dict[str, _ThrottleState] = {}
_lock = Lock()


def _lockout_for(failures: int, base_seconds: int) -> float:
    """Double the penalty per extra failure, capped at the configured maximum."""
    if failures <= 0:
        return 0.0
    cap = max(1, settings.LOGIN_MAX_LOCKOUT_SECONDS)
    return float(min(base_seconds * (2 ** (failures - 1)), cap))


def _record_failure(store: dict, key, budget: int, base_seconds: int) -> int:
    now = time.time()
    with _lock:
        if len(store) >= _MAX_TRACKED_KEYS:
            _purge(store, now)
        state = store.get(key)
        if state is None:
            state = _ThrottleState()
            store[key] = state
        state.failures += 1
        state.last_failure = now
        state.locked_until = now + _lockout_for(state.failures - budget, base_seconds)
        return state.lockout_remaining(now)


def _purge(store: dict, now: float) -> None:
    for key in [k for k, s in store.items() if s.locked_until <= now and now - s.last_failure > _RETENTION_SECONDS]:
        del store[key]


def lockout_remaining(ip: str, username: str) -> int:
    """Seconds the caller must wait before retrying, 0 when allowed to try."""
    now = time.time()
    with _lock:
        account = _by_account.get((ip, username))
        by_ip = _by_ip.get(ip)
    # Report the longer of the two, so neither budget is silently bypassed.
    return max(
        account.lockout_remaining(now) if account else 0,
        by_ip.lockout_remaining(now) if by_ip else 0,
    )


def record_failure(ip: str, username: str) -> int:
    """Register a failed attempt on both budgets. Returns seconds now locked."""
    per_account = _record_failure(
        _by_account,
        (ip, username),
        max(1, settings.LOGIN_MAX_ATTEMPTS),
        max(1, settings.LOGIN_LOCKOUT_SECONDS),
    )
    per_ip = _record_failure(
        _by_ip,
        ip,
        max(1, settings.LOGIN_MAX_ATTEMPTS_PER_IP),
        max(1, settings.LOGIN_LOCKOUT_SECONDS),
    )
    return max(per_account, per_ip)


def record_success(ip: str, username: str) -> None:
    """Clear the per-account budget after a valid login."""
    with _lock:
        _by_account.pop((ip, username), None)
        _by_ip.pop(ip, None)


def reset() -> None:
    """Clear all counters. Intended for tests only."""
    with _lock:
        _by_account.clear()
        _by_ip.clear()