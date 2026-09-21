import hashlib
import hmac
import secrets
import time
from datetime import UTC, datetime, timedelta

import bcrypt
from jose import JWTError, jwt

from app.core.config import settings


def compute_hmac_sha256(key: str, message: str) -> str:
    return hmac.new(key.encode(), message.encode(), hashlib.sha256).hexdigest()

def verify_request_signature(account: str, timestamp: int, nonce: str, server: str, company: str, ea_version: str, license_key: str, provided_signature: str) -> bool:
    message = f"{account}|{timestamp}|{nonce}|{server}|{company}|{ea_version}"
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
    expire = datetime.now(UTC) + timedelta(minutes=settings.ADMIN_TOKEN_EXPIRE_MINUTES)
    to_encode = {"sub": username, "exp": expire}
    encoded_jwt = jwt.encode(to_encode, settings.ADMIN_SECRET_KEY, algorithm="HS256")
    return encoded_jwt

def verify_admin_token(token: str) -> str | None:
    try:
        payload = jwt.decode(token, settings.ADMIN_SECRET_KEY, algorithms=["HS256"])
        username: str = payload.get("sub")
        if username is None:
            return None
        return username
    except JWTError:
        return None

def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode(), salt).decode()

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode(), hashed_password.encode())
