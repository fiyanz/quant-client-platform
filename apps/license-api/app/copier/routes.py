"""HTTP surface for the copier service.

Two callers with different trust levels share this module:

* a **master** publishes, and proves it with a shared secret from the
  environment. It is operator-owned, so a single key is enough and there is no
  per-client row to manage.
* a **slave** polls, and proves it with the licence key it already has. Copy
  trading is therefore license-gated for free: a slave without a valid licence
  cannot read signals, so revoking a client stops their copying as well as their
  own trading.
"""

import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.copier import service
from app.copier.schemas import (
    PublishResponse,
    SignalOut,
    SignalPublish,
    SignalsResponse,
)
from app.core.clock import to_epoch
from app.core.config import settings
from app.models.models import Account, License, LicenseStatus
from app.services import license_service

router = APIRouter()


async def _resolve_master(session: AsyncSession, account_number: str, broker_server: str) -> int:
    """Map a master's identity to its stored account id.

    Signals are filed against the account so a slave can ask for exactly one
    master's stream, and so two masters on different brokers with the same account
    number cannot collide.
    """
    account = await session.scalar(
        select(Account).where(
            Account.account_number == account_number,
            Account.broker_server == broker_server,
        )
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Master account not registered")
    return account.id


def require_master_key(x_master_key: str = Header(default="")) -> None:
    """Shared-secret check for the publish endpoint.

    Refuses everything when the key is unset, so a deployment that never
    configured it cannot be pushed signals by an anonymous caller. Compared in
    constant time so the key cannot be recovered by timing the response.
    """
    expected = settings.COPIER_MASTER_KEY
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="Copier publishing is not configured on this server",
        )
    if not hmac.compare_digest(x_master_key, expected):
        raise HTTPException(status_code=401, detail="Invalid master key")


async def require_slave_license(
    x_license_key: str = Header(default=""),
    db: AsyncSession = Depends(get_db),
) -> License:
    """A slave must present a licence that is currently usable.

    Returns the licence together with whether it may still open new positions.
    A lapsed licence is refused outright here: this endpoint is about *new* work,
    and the slave's own licence check already fails closed on its own chart. What
    the grace mechanism does cover is managing positions when the API is
    unreachable, which is a different situation and handled in the EA.
    """
    key = x_license_key.strip()
    if not key:
        raise HTTPException(status_code=401, detail="Missing license key")

    lic = await db.scalar(select(License).where(License.key == key))
    if lic is None:
        raise HTTPException(status_code=401, detail="Unknown license key")

    status, _ = license_service.check_status(lic)
    if status != LicenseStatus.ACTIVE:
        raise HTTPException(status_code=403, detail="License is not usable")
    return lic


@router.post("/signal", response_model=PublishResponse)
async def publish_signal(
    req: SignalPublish,
    master_account: str = Query(min_length=1, max_length=32),
    master_server: str = Query(min_length=1, max_length=64),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_master_key),
):
    """Store one signal from a master.

    Returns 200 with ``created: false`` when the key was already stored. A master
    that retries after a timeout must not be told it failed, because the outcome
    it wanted -- the signal being available to slaves -- already holds.
    """
    account_id = await _resolve_master(db, master_account, master_server)
    created = await service.publish(db, account_id, req)
    return PublishResponse(status="success", created=created)


@router.get("/signals", response_model=SignalsResponse)
async def fetch_signals(
    master_account: str = Query(min_length=1, max_length=32),
    master_server: str = Query(min_length=1, max_length=64),
    since: int = Query(default=0, ge=0),
    allow_open: bool = Query(
        default=True,
        description="Set false to receive only close/modify signals.",
    ),
    db: AsyncSession = Depends(get_db),
    _license: License = Depends(require_slave_license),
):
    """Signals for one master that the caller has not seen yet.

    ``cursor`` is the highest id returned. A slave persists it, so a dropped
    response costs a repeat rather than a missed entry, and re-applying is safe
    because each signal carries a unique key the slave dedupes on.
    """
    account_id = await _resolve_master(db, master_account, master_server)
    rows = await service.fetch_since(db, account_id, since, allow_open=allow_open)
    cursor = rows[-1].id if rows else since
    return SignalsResponse(
        cursor=cursor,
        signals=[
            SignalOut(
                id=row.id,
                signal_key=row.signal_key,
                action=row.action,
                symbol=row.symbol,
                magic=row.magic,
                volume=row.volume,
                sl=row.sl,
                tp=row.tp,
                comment=row.comment,
                sent_at=to_epoch(row.sent_at),
            )
            for row in rows
        ],
    )
