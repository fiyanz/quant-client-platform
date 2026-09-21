import time

from app.core.security import (
    compute_hmac_sha256,
    validate_timestamp,
    verify_request_signature,
)


def test_compute_hmac_sha256():
    key = "test_key"
    msg = "hello"
    assert compute_hmac_sha256(key, msg) is not None

def test_validate_timestamp():
    now = int(time.time())
    assert validate_timestamp(now) == True
    assert validate_timestamp(now - 1000) == False

def test_verify_signature():
    # Generate signature using the same method
    license_key = "secret"
    account = "12345"
    timestamp = 1000
    nonce = "abc"
    server = "Broker-Server"
    company = "Broker"
    ea_version = "1.0.0"
    
    msg = f"{account}|{timestamp}|{nonce}|{server}|{company}|{ea_version}"
    sig = compute_hmac_sha256(license_key, msg)
    
    assert verify_request_signature(account, timestamp, nonce, server, company, ea_version, license_key, sig) == True
