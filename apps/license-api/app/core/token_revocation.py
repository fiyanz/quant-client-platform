"""JWT revocation denylist, keyed by the token's ``jti`` claim.

Signing a token out (POST /admin/auth/logout) cannot invalidate a stateless
JWT by itself, so revoked ids are remembered here until the token would have
expired anyway.

Scope: process-local, with the same caveat as ``app/services/nonce_store.py`` --
a restart clears the list and multiple workers do not share it. Because access
tokens are short lived (``ADMIN_TOKEN_EXPIRE_MINUTES``) the exposure window is
bounded, but a durable store (Redis) plus a ``token_version`` column on
``admin_users`` is the correct long-term fix. The column needs working Alembic
migrations first -- ``create_all`` will not add columns to an existing table.
"""

import time
from threading import Lock

# Backstop so a flood of logouts cannot grow the dict without limit.
_MAX_ENTRIES = 50_000

# jti -> epoch after which the entry is meaningless and may be dropped
_revoked: dict[str, float] = {}
_lock = Lock()


def revoke(jti: str, expires_at_epoch: int) -> None:
    """Blacklist ``jti`` until ``expires_at_epoch``."""
    with _lock:
        if len(_revoked) >= _MAX_ENTRIES:
            _purge(time.time())
        _revoked[jti] = float(expires_at_epoch)


def is_revoked(jti: str) -> bool:
    now = time.time()
    with _lock:
        expires_at = _revoked.get(jti)
        if expires_at is None:
            return False
        if expires_at <= now:
            # Already expired: the token is rejected by `exp` anyway.
            del _revoked[jti]
            return False
        return True


def _purge(now: float) -> None:
    """Drop settled entries. Caller must hold ``_lock``."""
    for jti in [j for j, exp in _revoked.items() if exp <= now]:
        del _revoked[jti]


def reset() -> None:
    """Clear the denylist. Intended for tests only."""
    with _lock:
        _revoked.clear()