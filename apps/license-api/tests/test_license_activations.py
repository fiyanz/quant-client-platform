"""Terminal activation limits: making ``licenses.max_activations`` real.

The column and the "Max Terminals: 1" label in the admin UI both predated any
code that read them, so a license could be used from unlimited terminals. These
tests pin the behaviour protocol v2 added to enforce it.

The property that matters most is in ``test_protocol_vectors.py``
(``terminal_id`` is inside the signed message). These cover the lifecycle around
it: one slot per installation, restarts costing nothing, a genuine second
terminal being refused, and the operator being able to free a slot again when a
client legitimately ends up with a new id.
"""

import time

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select

from app.core.security import create_admin_token, hash_password
from app.models.models import (
    Account,
    AdminUser,
    AuditLog,
    Client,
    License,
    LicenseActivation,
)
from tests.test_license_validate import (
    EA_VERSION,
    build_body_and_headers,
    license_key_for,
    new_nonce,
    seed_licensed_account,
)

TERMINAL_A = "aaaaaaaa1111222233334444"
TERMINAL_B = "bbbbbbbb5555666677778888"
TERMINAL_C = "cccccccc9999aaaabbbbcccc"
MT5_VERSION = "3.20-mt5"


@pytest.fixture
async def admin_headers(db_session) -> dict:
    """Same shape the other admin-facing test modules define locally."""
    username, password = "activationadmin", "a-long-enough-password"
    user = await db_session.scalar(select(AdminUser).where(AdminUser.username == username))
    if user is None:
        user = AdminUser(username=username, password_hash=hash_password(password))
        db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return {"Authorization": f"Bearer {create_admin_token(username)}"}


@pytest.fixture(autouse=True)
async def _clean_activations(db_session):
    """db_session spans the whole session, so this file's rows must not leak."""
    for model in (LicenseActivation, License, Account, Client, AuditLog):
        await db_session.execute(delete(model))
    await db_session.execute(
        delete(AdminUser).where(AdminUser.username == "activationadmin")
    )
    await db_session.commit()
    yield
    for model in (LicenseActivation, License, Account, Client, AuditLog):
        await db_session.execute(delete(model))
    await db_session.execute(
        delete(AdminUser).where(AdminUser.username == "activationadmin")
    )
    await db_session.commit()


async def _validate(client: AsyncClient, account: int, terminal_id: str, ea_version: str = EA_VERSION):
    body, headers = build_body_and_headers(
        license_key_for(account),
        account,
        new_nonce(),
        int(time.time()),
        ea_version=ea_version,
        terminal_id=terminal_id,
    )
    return await client.post("/v1/license/validate", json=body, headers=headers)


async def _activations(db_session, license_id: int) -> list[LicenseActivation]:
    return list(
        (
            await db_session.scalars(
                select(LicenseActivation).where(LicenseActivation.license_id == license_id)
            )
        ).all()
    )


# ---------------------------------------------------------------------------
# Claiming a slot
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_first_validation_claims_a_slot(client: AsyncClient, db_session):
    lic = await seed_licensed_account(db_session, 700001)

    resp = await _validate(client, 700001, TERMINAL_A)

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "valid"
    rows = await _activations(db_session, lic.id)
    assert len(rows) == 1
    assert rows[0].terminal_id == TERMINAL_A


@pytest.mark.asyncio
async def test_restarting_never_costs_a_second_slot(client: AsyncClient, db_session):
    """The case that made stable terminal ids mandatory.

    A VPS reboot or a plain restart of the terminal must be invisible to the
    limit. If the EA minted a fresh id per start, every restart would consume a
    slot and lock the client out of their own EA.
    """
    lic = await seed_licensed_account(db_session, 700002)

    for _ in range(3):
        assert (await _validate(client, 700002, TERMINAL_A)).json()["status"] == "valid"

    assert len(await _activations(db_session, lic.id)) == 1



@pytest.mark.asyncio
async def test_a_second_terminal_is_refused_at_the_limit(client: AsyncClient, db_session):
    await seed_licensed_account(db_session, 700003)

    assert (await _validate(client, 700003, TERMINAL_A)).json()["status"] == "valid"

    resp = await _validate(client, 700003, TERMINAL_B)

    assert resp.status_code == 200
    assert resp.json()["status"] == "activation_limit_reached"


@pytest.mark.asyncio
async def test_raising_the_limit_admits_the_second_terminal(
    client: AsyncClient, db_session, admin_headers
):
    lic = await seed_licensed_account(db_session, 700004)
    await _validate(client, 700004, TERMINAL_A)

    resp = await client.patch(
        f"/admin/licenses/{lic.id}", json={"max_activations": 2}, headers=admin_headers
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["max_activations"] == 2

    assert (await _validate(client, 700004, TERMINAL_B)).json()["status"] == "valid"
    assert len(await _activations(db_session, lic.id)) == 2


@pytest.mark.asyncio
async def test_lowering_the_limit_does_not_evict(client: AsyncClient, db_session, admin_headers):
    """Silently stopping a paying client's EA would be worse than the overrun."""
    lic = await seed_licensed_account(db_session, 700005)
    # Admit both terminals first, while the limit still allows it.
    await client.patch(f"/admin/licenses/{lic.id}", json={"max_activations": 2}, headers=admin_headers)
    await _validate(client, 700005, TERMINAL_A)
    await _validate(client, 700005, TERMINAL_B)

    await client.patch(f"/admin/licenses/{lic.id}", json={"max_activations": 1}, headers=admin_headers)

    assert len(await _activations(db_session, lic.id)) == 2
    assert (await _validate(client, 700005, TERMINAL_A)).json()["status"] == "valid"
    assert (await _validate(client, 700005, TERMINAL_C)).json()["status"] == "activation_limit_reached"



# ---------------------------------------------------------------------------
# It must not interfere with the existing lifecycle
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_suspended_license_does_not_burn_slots(client: AsyncClient, db_session, admin_headers):
    """A key nobody can trade with must not occupy its clients' slots.

    Otherwise unsuspending it would find every terminal already registered and
    refuse the real one.
    """
    lic = await seed_licensed_account(db_session, 700006)
    await _validate(client, 700006, TERMINAL_A)

    await client.patch(f"/admin/licenses/{lic.id}", json={"status": "suspended"}, headers=admin_headers)
    resp = await _validate(client, 700006, TERMINAL_B)

    assert resp.json()["status"] == "suspended"
    assert len(await _activations(db_session, lic.id)) == 1


@pytest.mark.asyncio
async def test_renewal_keeps_the_existing_slot(client: AsyncClient, db_session, admin_headers):
    """Renewal updates the license row, so a slot must not be reset by it."""
    lic = await seed_licensed_account(db_session, 700007)
    await _validate(client, 700007, TERMINAL_A)

    resp = await client.post(
        f"/admin/licenses/{lic.id}/renew",
        json={"duration_type": "monthly", "duration_value": 1},
        headers=admin_headers,
    )
    assert resp.status_code == 200, resp.text

    assert (await _validate(client, 700007, TERMINAL_A)).json()["status"] == "valid"
    assert len(await _activations(db_session, lic.id)) == 1


# ---------------------------------------------------------------------------
# The field itself
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_terminal_id_is_required(client: AsyncClient, db_session):
    """Without it there is nothing to count, and nothing to sign."""
    await seed_licensed_account(db_session, 700008)
    body, headers = build_body_and_headers(
        license_key_for(700008), 700008, new_nonce(), int(time.time())
    )
    del body["terminal_id"]

    resp = await client.post("/v1/license/validate", json=body, headers=headers)

    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_tampering_with_the_terminal_id_fails_the_signature(
    client: AsyncClient, db_session
):
    """An unsigned field would be a lie: the client could just make one up."""
    await seed_licensed_account(db_session, 700009)
    body, headers = build_body_and_headers(
        license_key_for(700009), 700009, new_nonce(), int(time.time())
    )
    body["terminal_id"] = TERMINAL_C  # signed as TERMINAL_ID, now claims to be C

    resp = await client.post("/v1/license/validate", json=body, headers=headers)

    assert resp.status_code == 401
    assert "signature" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_platform_is_recorded_from_the_build_tag(
    client: AsyncClient, db_session, admin_headers
):
    lic = await seed_licensed_account(db_session, 700010)
    # Two terminals, so the second one has to be admitted before it can be recorded.
    await client.patch(f"/admin/licenses/{lic.id}", json={"max_activations": 2}, headers=admin_headers)

    await _validate(client, 700010, TERMINAL_A, ea_version=EA_VERSION)
    await _validate(client, 700010, TERMINAL_B, ea_version=MT5_VERSION)

    rows = {r.terminal_id: r.platform for r in await _activations(db_session, lic.id)}
    assert rows == {TERMINAL_A: "mt4", TERMINAL_B: "mt5"}



# ---------------------------------------------------------------------------
# Operator controls
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_admin_can_free_one_slot_then_all(client: AsyncClient, db_session, admin_headers):
    """The escape hatch for a client who reinstalled or changed username."""
    lic = await seed_licensed_account(db_session, 700011)
    await _validate(client, 700011, TERMINAL_A)
    await client.patch(f"/admin/licenses/{lic.id}", json={"max_activations": 2}, headers=admin_headers)
    await _validate(client, 700011, TERMINAL_B)

    listing = await client.get(f"/admin/licenses/{lic.id}/activations", headers=admin_headers)
    assert listing.status_code == 200, listing.text
    body = listing.json()
    assert body["used"] == 2
    assert body["max_activations"] == 2

    victim = next(a for a in body["activations"] if a["terminal_id"] == TERMINAL_A)
    freed = await client.delete(
        f"/admin/licenses/{lic.id}/activations/{victim['id']}", headers=admin_headers
    )
    assert freed.status_code == 200, freed.text
    assert freed.json()["used"] == 1

    # The freed slot is genuinely available again, not just hidden from a count.
    assert (await _validate(client, 700011, TERMINAL_C)).json()["status"] == "valid"

    reset = await client.delete(f"/admin/licenses/{lic.id}/activations", headers=admin_headers)
    assert reset.status_code == 200, reset.text
    assert reset.json()["used"] == 0


@pytest.mark.asyncio
async def test_releasing_an_activation_from_another_license_is_refused(
    client: AsyncClient, db_session, admin_headers
):
    """Activation ids are not a licence-wide handle for deletion."""
    first = await seed_licensed_account(db_session, 700012)
    second = await seed_licensed_account(db_session, 700013)
    await _validate(client, 700012, TERMINAL_A)
    await _validate(client, 700013, TERMINAL_A)

    row = (await _activations(db_session, second.id))[0]
    resp = await client.delete(
        f"/admin/licenses/{first.id}/activations/{row.id}", headers=admin_headers
    )

    assert resp.status_code == 404
    assert len(await _activations(db_session, second.id)) == 1

