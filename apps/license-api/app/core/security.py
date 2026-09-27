import hashlib
import hmac
import secrets
import time
import uuid
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from jwt import InvalidTokenError

from app.core import token_revocation
from app.core.config import settings
from app.core.protocol import build_request_message

JWT_ALGORITHM = "HS256"
JWT_ISSUER = "ea-platform-license-api"
JWT_AUDIENCE = "ea-platform-admin-ui"

# Verifying against a throwaway hash when the username is unknown keeps the
# response time of "no such user" and "wrong password" indistinguishable, so the
# login endpoint cannot be used to enumerate admin accounts.
_DUMMY_PASSWORD_HASH = bcrypt.hashpw(b"not-a-real-password", bcrypt.gensalt())


def compute_hmac_sha256(key: str, message: str) -> str:
    return hmac.new(key.encode(), message.encode(), hashlib.sha256).hexdigest()

def verify_request_signature(account: str, timestamp: int, nonce: str, server: str, company: str, ea_version: str, terminal_id: str, license_key: str, provided_signature: str) -> bool:
    message = build_request_message(account, timestamp, nonce, server, company, ea_version, terminal_id)
    expected = compute_hmac_sha256(license_key, message)
    return hmac.compare_digest(expected, provided_signature)

def sign_response(status: str, expires_at: int, grace_hours: int, nonce: str, server_time: int, license_key: str) -> str:
    message = f"{status}|{expires_at}|{grace_hours}|{nonce}|{server_time}"
    return compute_hmac_sha256(license_key, message)

def validate_timestamp(timestamp: int) -> bool:
    now = int(time.time())
    return abs(now - timestamp) <= settings.TIMESTAMP_TOLERANCE_SECONDS

def generate_license_key() -> str:
    return "sk_live_" + secrets.token_urlsafe(32)

def create_admin_token(username: str) -> str:
    """Issue a short-lived admin access token.

    Replaces the previous python-jose token, which carried only `sub`/`exp` and
    therefore could not be individually revoked. `jti` enables sign-out and
    `iss`/`aud` stop a token minted for something else from being replayed here.
    """
    now = datetime.now(UTC)
    payload = {
        "sub": username,
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(minutes=settings.ADMIN_TOKEN_EXPIRE_MINUTES),
        "jti": uuid.uuid4().hex,
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
    }
    return jwt.encode(payload, settings.ADMIN_SECRET_KEY, algorithm=JWT_ALGORITHM)

def decode_admin_token(token: str) -> dict | None:
    """Verify a token and return its claims, or None if it is not usable.

    `algorithms` is pinned so the `alg` header cannot be used to downgrade the
    signature check, and `require` makes a token missing any of these claims
    invalid rather than silently tolerated.
    """
    try:
        return jwt.decode(
            token,
            settings.ADMIN_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
            audience=JWT_AUDIENCE,
            issuer=JWT_ISSUER,
            options={"require": ["exp", "sub", "jti", "iat"]},
        )
    except InvalidTokenError:
        return None

def verify_admin_token(token: str) -> str | None:
    payload = decode_admin_token(token)
    if payload is None:
        return None
    if token_revocation.is_revoked(payload.get("jti", "")):
        return None
    username = payload.get("sub")
    if not isinstance(username, str) or not username:
        return None
    return username

def revoke_admin_token(token: str) -> bool:
    """Blacklist a token until it would have expired anyway. True if revoked."""
    payload = decode_admin_token(token)
    if payload is None:
        return False
    jti = payload.get("jti")
    if not isinstance(jti, str) or not jti:
        return False
    token_revocation.revoke(jti, int(payload["exp"]))
    return True

def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode(), salt).decode()

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode(), hashed_password.encode())

def burn_password_comparison(plain_password: str) -> None:
    """Spend the same bcrypt work as a real check, then discard the result."""
    bcrypt.checkpw(plain_password.encode(), _DUMMY_PASSWORD_HASH)
