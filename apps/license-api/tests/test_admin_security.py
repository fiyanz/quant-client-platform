"""Security regression tests for the admin surface.

Covers the hardening added in the Fase 3 pass: the admin bootstrap route being
closed by default, login throttling, server-side token revocation, JWT claim
strictness, and baseline response headers.
"""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.config import settings
from app.core.security import (
    JWT_ALGORITHM,
    JWT_AUDIENCE,
    JWT_ISSUER,
    create_admin_token,
    hash_password,
    verify_admin_token,
)
from app.models.models import AdminUser

ADMIN_USERNAME = "secadmin"
ADMIN_PASSWORD = "correct-horse-battery-staple"


@pytest.fixture
async def admin_user(db_session):
    """Insert an admin directly, so these tests do not depend on test ordering."""
    user = await db_session.scalar(select(AdminUser).where(AdminUser.username == ADMIN_USERNAME))
    if user is None:
        user = AdminUser(username=ADMIN_USERNAME, password_hash=hash_password(ADMIN_PASSWORD))
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)
    return user


@pytest.fixture
def auth_headers(admin_user):
    token = create_admin_token(ADMIN_USERNAME)
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Admin bootstrap route
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_admin_register_is_disabled_by_default(client: AsyncClient):
    """The shipped default is off; an open bootstrap route is a takeover risk."""
    previous = settings.ALLOW_ADMIN_REGISTER
    settings.ALLOW_ADMIN_REGISTER = False
    try:
        resp = await client.post(
            "/admin/auth/register", json={"username": "intruder", "password": "a-long-enough-password"}
        )
    finally:
        settings.ALLOW_ADMIN_REGISTER = previous

    # 404 rather than 403: a disabled route should not be advertised.
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_admin_register_rejects_weak_password(client: AsyncClient):
    resp = await client.post("/admin/auth/register", json={"username": "weakpw", "password": "short"})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_admin_register_rejects_second_admin(client: AsyncClient, admin_user):
    resp = await client.post(
        "/admin/auth/register", json={"username": "second", "password": "a-long-enough-password"}
    )
    assert resp.status_code == 400
    assert "already exists" in resp.json()["detail"].lower()


# ---------------------------------------------------------------------------
# Login throttling
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_login_is_throttled_after_repeated_failures(client: AsyncClient, admin_user):
    payload = {"username": ADMIN_USERNAME, "password": "definitely-wrong"}

    saw_429 = None
    for _ in range(settings.LOGIN_MAX_ATTEMPTS + 10):
        resp = await client.post("/admin/auth/login", json=payload)
        if resp.status_code == 429:
            saw_429 = resp
            break
        assert resp.status_code == 401, f"unexpected status {resp.status_code}"

    assert saw_429 is not None, "login was never throttled -- brute force is unmitigated"
    assert int(saw_429.headers["Retry-After"]) > 0
    assert saw_429.json()["detail"] != "Invalid credentials"


@pytest.mark.asyncio
async def test_successful_login_clears_the_throttle(client: AsyncClient, admin_user):
    for _ in range(settings.LOGIN_MAX_ATTEMPTS):
        await client.post("/admin/auth/login", json={"username": ADMIN_USERNAME, "password": "wrong"})

    ok = await client.post("/admin/auth/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD})
    assert ok.status_code == 200

    # The account is usable again straight away.
    again = await client.post("/admin/auth/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD})
    assert again.status_code == 200


@pytest.mark.asyncio
async def test_login_does_not_reveal_whether_the_user_exists(client: AsyncClient, admin_user):
    """Identical response for 'no such user' and 'wrong password'."""
    unknown = await client.post("/admin/auth/login", json={"username": "nosuchuser", "password": "whatever-12345"})
    wrong = await client.post("/admin/auth/login", json={"username": ADMIN_USERNAME, "password": "whatever-12345"})

    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json()


# ---------------------------------------------------------------------------
# Token revocation
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_logout_revokes_the_access_token(client: AsyncClient, admin_user):
    login = await client.post(
        "/admin/auth/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD}
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    before = await client.get("/admin/clients", headers=headers)
    assert before.status_code == 200

    logout = await client.post("/admin/auth/logout", headers=headers)
    assert logout.status_code == 200

    # localStorage being cleared in the browser is not a sign-out; the server
    # must reject the same token.
    after = await client.get("/admin/clients", headers=headers)
    assert after.status_code == 401


@pytest.mark.asyncio
async def test_logout_leaves_other_sessions_working(client: AsyncClient, admin_user):
    first = await client.post("/admin/auth/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD})
    second = await client.post("/admin/auth/login", json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD})
    first_headers = {"Authorization": f"Bearer {first.json()['access_token']}"}
    second_headers = {"Authorization": f"Bearer {second.json()['access_token']}"}

    await client.post("/admin/auth/logout", headers=first_headers)

    assert (await client.get("/admin/clients", headers=first_headers)).status_code == 401
    assert (await client.get("/admin/clients", headers=second_headers)).status_code == 200


@pytest.mark.asyncio
async def test_logout_requires_authentication(client: AsyncClient):
    assert (await client.post("/admin/auth/logout")).status_code == 401


# ---------------------------------------------------------------------------
# JWT strictness
# ---------------------------------------------------------------------------
def test_issued_token_carries_revocation_and_scope_claims():
    claims = jwt.decode(
        create_admin_token(ADMIN_USERNAME),
        settings.ADMIN_SECRET_KEY,
        algorithms=[JWT_ALGORITHM],
        audience=JWT_AUDIENCE,
        issuer=JWT_ISSUER,
    )
    for claim in ("sub", "iat", "nbf", "exp", "jti", "iss", "aud"):
        assert claim in claims, f"missing {claim}"
    assert claims["sub"] == ADMIN_USERNAME
    assert claims["iss"] == JWT_ISSUER
    assert claims["aud"] == JWT_AUDIENCE


def test_token_signed_with_a_different_secret_is_rejected():
    forged = jwt.encode(
        {
            "sub": ADMIN_USERNAME,
            "jti": "x",
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=5),
            "iss": JWT_ISSUER,
            "aud": JWT_AUDIENCE,
        },
        "not-the-real-secret",
        algorithm=JWT_ALGORITHM,
    )
    assert verify_admin_token(forged) is None


def test_token_with_alg_none_is_rejected():
    """Pinning `algorithms` must make the classic alg=none bypass fail."""
    unsigned = jwt.encode(
        {"sub": ADMIN_USERNAME, "jti": "x", "exp": datetime.now(UTC) + timedelta(minutes=5)},
        key="",
        algorithm="none",
    )
    assert verify_admin_token(unsigned) is None


def test_token_missing_required_claims_is_rejected():
    for missing in ("jti", "iat", "exp"):
        claims = {
            "sub": ADMIN_USERNAME,
            "jti": "x",
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=5),
            "iss": JWT_ISSUER,
            "aud": JWT_AUDIENCE,
        }
        claims.pop(missing)
        token = jwt.encode(claims, settings.ADMIN_SECRET_KEY, algorithm=JWT_ALGORITHM)
        assert verify_admin_token(token) is None, f"token without {missing} was accepted"


def test_expired_token_is_rejected():
    token = jwt.encode(
        {
            "sub": ADMIN_USERNAME,
            "jti": "x",
            "iat": datetime.now(UTC) - timedelta(hours=2),
            "exp": datetime.now(UTC) - timedelta(hours=1),
            "iss": JWT_ISSUER,
            "aud": JWT_AUDIENCE,
        },
        settings.ADMIN_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )
    assert verify_admin_token(token) is None


def test_token_for_a_different_audience_is_rejected():
    token = jwt.encode(
        {
            "sub": ADMIN_USERNAME,
            "jti": "x",
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=5),
            "iss": JWT_ISSUER,
            "aud": "some-other-service",
        },
        settings.ADMIN_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )
    assert verify_admin_token(token) is None


# ---------------------------------------------------------------------------
# Response headers
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_responses_carry_baseline_security_headers(client: AsyncClient):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Referrer-Policy"] == "no-referrer"
    assert "geolocation=()" in resp.headers["Permissions-Policy"]
