"""Anti-replay store for license validation nonces (Protocol v1, rule 2).

A nonce may be presented at most once per replay window; a second presentation
of the same nonce is a replay and must be rejected with ``401``.

Scope: this store is **process-local**. That is correct for the single-worker
deployment shipped in ``docker-compose.yml``, but it must be swapped for a
shared store (Redis / a dedicated table) before running multiple API workers or
replicas, otherwise replay protection silently weakens to "per worker".
"""

import time
from threading import Lock

# Upper bound on retained nonces. At 3 validations/hour/client this is roughly
# 40 years of history for 1 client, i.e. it exists purely as a memory guard.
_MAX_ENTRIES = 200_000

# nonce -> epoch at which the claim expires
_claims: dict[str, float] = {}
_lock = Lock()


def claim_nonce(nonce: str, ttl_seconds: int) -> bool:
    """Atomically claim ``nonce`` for ``ttl_seconds``.

    Returns ``True`` when the nonce is new (caller may proceed) and ``False``
    when it was already claimed and has not yet expired (replay detected).
    """
    now = time.time()
    with _lock:
        if len(_claims) >= _MAX_ENTRIES:
            _purge(now)

        expires_at = _claims.get(nonce)
        if expires_at is not None and expires_at > now:
            return False

        _claims[nonce] = now + ttl_seconds
        return True


def _purge(now: float) -> None:
    """Drop expired claims. Caller must hold ``_lock``."""
    for nonce in [n for n, expires_at in _claims.items() if expires_at <= now]:
        del _claims[nonce]


def reset() -> None:
    """Clear all claims. Intended for tests only."""
    with _lock:
        _claims.clear()