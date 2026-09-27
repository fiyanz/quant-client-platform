"""Version-format validation and min_version fail-open behaviour.

Guards a specific operational trap: the admin dashboard used to *display*
versions with a "v" prefix, which invited operators to type it into the release
form. Because min_version enforcement fails closed, a stored "v3.20" would have
blocked every EA on every platform while the error blamed the client's build.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.protocol import (
    DEFAULT_MIN_EA_VERSION,
    compare_version,
    is_valid_version,
    parse_version,
)
from app.core.security import create_admin_token, hash_password
from app.models.models import AdminUser, Release
from app.services import license_service

SHA = "a" * 64


@pytest.fixture(autouse=True)
async def _clean_releases(db_session):
    """Release rows are shared across the suite and `version` is UNIQUE.

    Without this, a release created by one test makes the next one fail on a
    duplicate-key error, and leftover rows change which release counts as
    "newest" for get_min_version().
    """
    from sqlalchemy import delete

    await db_session.execute(delete(Release))
    await db_session.commit()
    yield
    await db_session.execute(delete(Release))
    await db_session.commit()


@pytest.fixture
async def admin_headers(db_session) -> dict:
    username, password = "releaseadmin", "a-long-enough-password"
    user = await db_session.scalar(select(AdminUser).where(AdminUser.username == username))
    if user is None:
        user = AdminUser(username=username, password_hash=hash_password(password))
        db_session.add(user)
    else:
        user.password_hash = hash_password(password)
    await db_session.commit()
    await db_session.refresh(user)
    return {"Authorization": f"Bearer {create_admin_token(username)}"}


# ---------------------------------------------------------------------------
# Version string validation
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("value", ["3.20", "3.20.1", "3.20-mt5", "3.20.1-mt5", "10.0"])
def test_valid_version_strings_accepted(value: str):
    assert is_valid_version(value) is True


@pytest.mark.parametrize(
    "value",
    ["v3.20", "V3.20", "3", "3.", "3.20.", "", "abc", "3.20-", "-3.20", "3,20", "3.20 mt5", "3.20_mt5"],
)
def test_invalid_version_strings_rejected(value: str):
    assert is_valid_version(value) is False


def test_leading_v_is_still_unparseable_for_comparison():
    """compare_version stays strict even though min_version enforcement is not."""
    assert parse_version("v3.20") is None
    assert compare_version("3.20-mt5", "v3.20") is False


@pytest.mark.asyncio
@pytest.mark.parametrize("version", ["3.20", "3.20.1", "3.20-mt5"])
async def test_publish_release_accepts_valid_versions(
    client: AsyncClient, admin_headers, version: str
):
    resp = await client.post(
        "/admin/releases",
        json={"version": version, "min_supported": "3.20", "sha256_hash": SHA},
        headers=admin_headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["version"] == version


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", ["v3.20", "V3.20", "3", "3.20.", "abc", ""])
async def test_publish_release_rejects_malformed_version(
    client: AsyncClient, admin_headers, bad: str
):
    resp = await client.post(
        "/admin/releases",
        json={"version": bad, "min_supported": "3.20", "sha256_hash": SHA},
        headers=admin_headers,
    )
    assert resp.status_code == 422, resp.text


@pytest.mark.asyncio
async def test_publish_release_rejects_malformed_min_supported(client: AsyncClient, admin_headers):
    resp = await client.post(
        "/admin/releases",
        json={"version": "3.20", "min_supported": "v3.20", "sha256_hash": SHA},
        headers=admin_headers,
    )
    assert resp.status_code == 422
    assert "min_supported" in resp.text


# ---------------------------------------------------------------------------
# min_version fail-open
# ---------------------------------------------------------------------------
async def _add_release(db_session, version: str, min_supported: str) -> Release:
    release = Release(
        version=version, min_supported=min_supported, sha256_hash=SHA, revoked=False
    )
    db_session.add(release)
    await db_session.commit()
    await db_session.refresh(release)
    return release


@pytest.mark.asyncio
async def test_min_version_uses_the_newest_release(db_session):
    await _add_release(db_session, "3.10", "3.00")
    newest = await _add_release(db_session, "3.20-mt5", "3.20")

    resolved = await license_service.get_min_version(db_session)
    assert resolved == newest.min_supported


@pytest.mark.asyncio
async def test_corrupt_min_version_is_ignored_not_enforced(db_session):
    """Broken operator data must not be able to stop trading.

    A dedicated handler is attached to the logger under test rather than relying
    on caplog's root-handler plumbing, so the assertion cannot be broken by an
    unrelated test reconfiguring logging.
    """
    import logging

    records: list[str] = []

    class _Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record.getMessage())

    handler = _Capture()
    log = logging.getLogger("license-api.license")
    previous_disabled = log.disabled
    log.disabled = False
    log.addHandler(handler)
    previous_level = log.level
    log.setLevel(logging.WARNING)
    try:
        release = await _add_release(db_session, "3.20", "v3.20")
        resolved = await license_service.get_min_version(db_session)
    finally:
        log.removeHandler(handler)
        log.setLevel(previous_level)
        log.disabled = previous_disabled

    assert resolved == DEFAULT_MIN_EA_VERSION
    assert release.min_supported == "v3.20"  # stored value untouched, still visible
    assert any("v3.20" in message for message in records), (
        f"expected a warning naming the bad value, got: {records}"
    )
    # And the consequence: an up-to-date EA is not blocked by it.
    assert compare_version("3.20-mt5", resolved) is True


@pytest.mark.asyncio
async def test_revoked_release_does_not_set_the_minimum(db_session):
    release = await _add_release(db_session, "3.20", "9.99")
    release.revoked = True
    await db_session.commit()

    assert await license_service.get_min_version(db_session) == DEFAULT_MIN_EA_VERSION


@pytest.mark.asyncio
async def test_legacy_malformed_row_is_still_readable_by_the_api(client: AsyncClient, db_session, admin_headers):
    """A bad row must render, not 500 -- otherwise the admin cannot see and fix it."""
    release = await _add_release(db_session, "3.20", "v3.20")

    resp = await client.get("/admin/releases", headers=admin_headers)
    assert resp.status_code == 200, resp.text
    rows = {row["id"]: row for row in resp.json()}
    assert rows[release.id]["min_supported"] == "v3.20"
