"""Execute the License Validation Protocol v1 test vectors.

Source of truth: ``docs/protocol/test-vectors.json``.

Every vector is checked against two independent implementations:

1. the server implementation (``app.core.security``), and
2. ``mql4_compute_hmac`` below -- a line-by-line Python port of
   ``apps/ea-mt4/src/Include/Crypto/Hmac.mqh``.

The second one matters because MQL4 cannot be compiled or executed in CI. If
``Hmac.mqh`` is ever edited, ``mql4_compute_hmac`` must be updated to match, and
these tests are what will catch the two sides drifting apart.

Test names intentionally contain ``test_vector`` so the ``protocol-check``
workflow can select them with ``-k test_vector``.
"""

import hashlib
import json
from pathlib import Path

import pytest

from app.core.protocol import _WIRE_STATUS_BY_INTERNAL, WIRE_STATUSES
from app.core.security import (
    compute_hmac_sha256,
    sign_response,
    verify_request_signature,
)

VECTORS_PATH = Path(__file__).resolve().parents[3] / "docs" / "protocol" / "test-vectors.json"

# Mirrors apps/ea-mt4/src/Include/Crypto/Hmac.mqh -- keep in lockstep with it.
SHA256_BLOCK_SIZE = 64
SHA256_DIGEST_SIZE = 32
IPAD = 0x36
OPAD = 0x5C


def mql4_compute_hmac(key: str, message: str) -> str:
    """Python port of Hmac.mqh::ComputeHMAC (both key-pad branches included)."""
    key_bytes = key.encode("utf-8")
    msg_bytes = message.encode("utf-8")

    if len(key_bytes) > SHA256_BLOCK_SIZE:
        # MQL4: CryptEncode, then ArrayResize(key_bytes, 64) and zero the tail.
        digest = hashlib.sha256(key_bytes).digest()
        key_bytes = digest + b"\x00" * (SHA256_BLOCK_SIZE - SHA256_DIGEST_SIZE)
    elif len(key_bytes) < SHA256_BLOCK_SIZE:
        key_bytes = key_bytes + b"\x00" * (SHA256_BLOCK_SIZE - len(key_bytes))

    o_key_pad = bytes(b ^ OPAD for b in key_bytes)
    i_key_pad = bytes(b ^ IPAD for b in key_bytes)

    i_hash = hashlib.sha256(i_key_pad + msg_bytes).digest()
    return hashlib.sha256(o_key_pad + i_hash).hexdigest()


def _load_vectors() -> list[dict]:
    if not VECTORS_PATH.is_file():
        pytest.fail(f"Protocol test vectors not found at {VECTORS_PATH}")
    document = json.loads(VECTORS_PATH.read_text(encoding="utf-8"))
    assert document["protocol_version"] == "2", "unexpected protocol version in vectors file"
    vectors = document["vectors"]
    ids = [v["id"] for v in vectors]
    assert len(ids) == len(set(ids)), f"duplicate vector ids: {ids}"
    return vectors


VECTORS = _load_vectors()
REQUEST_VECTORS = [v for v in VECTORS if v["kind"] == "request"]
RESPONSE_VECTORS = [v for v in VECTORS if v["kind"] == "response"]
HMAC_VECTORS = [v for v in VECTORS if v["kind"] == "hmac"]


def _case(vector_id: str) -> dict:
    return next(v for v in VECTORS if v["id"] == vector_id)


def _canonical_request_message(request: dict) -> str:
    return (
        f"{request['account']}|{request['timestamp']}|{request['nonce']}|"
        f"{request['server']}|{request['company']}|{request['ea_version']}|"
        f"{request['terminal_id']}"
    )


def _canonical_response_message(response: dict) -> str:
    return (
        f"{response['status']}|{response['expires_at']}|{response['grace_hours']}|"
        f"{response['nonce']}|{response['server_time']}"
    )


# ---------------------------------------------------------------------------
# Structural guarantees of the vectors file itself
# ---------------------------------------------------------------------------
def test_vector_file_is_populated():
    """No placeholder digests may survive -- that is what silently skips coverage."""
    for vector in VECTORS:
        for field, value in vector.items():
            assert "COMPUTE_AT_BUILD" not in str(value), f"{vector['id']}.{field} is still a placeholder"
        for field in ("expected_request_signature", "expected_response_signature", "expected_hmac"):
            if field in vector:
                digest = vector[field]
                assert len(digest) == 64, f"{vector['id']}.{field} is not a SHA-256 hex digest"
                assert all(c in "0123456789abcdef" for c in digest), f"{vector['id']}.{field} is not lowercase hex"


def test_vector_kinds_are_known():
    assert {v["kind"] for v in VECTORS} <= {"request", "response", "hmac"}


def test_vector_covers_every_wire_status():
    """Every status the API can emit must have a signed response vector.

    Driven by the real mapping, not a hand-written list, so adding a status to
    protocol.py without a vector fails here instead of shipping undocumented.
    """
    signed = {v["response"]["status"] for v in RESPONSE_VECTORS}
    missing = WIRE_STATUSES - signed
    assert not missing, f"no response vector for wire status(es): {sorted(missing)}"


def test_every_wire_status_is_distinct():
    """Two internal statuses collapsing to one wire value would be a bug."""
    assert len(WIRE_STATUSES) == len(_WIRE_STATUS_BY_INTERNAL)


# ---------------------------------------------------------------------------
# Request signature vectors
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("vector", REQUEST_VECTORS, ids=lambda v: v["id"])
def test_vector_request_message_is_canonical(vector: dict):
    assert _canonical_request_message(vector["request"]) == vector["expected_request_message"]


@pytest.mark.parametrize("vector", REQUEST_VECTORS, ids=lambda v: v["id"])
def test_vector_request_signature_server(vector: dict):
    request = vector["request"]
    actual = verify_request_signature(
        request["account"],
        request["timestamp"],
        request["nonce"],
        request["server"],
        request["company"],
        request["ea_version"],
        request["terminal_id"],
        vector["license_key"],
        vector["expected_request_signature"],
    )
    assert actual is True


@pytest.mark.parametrize("vector", REQUEST_VECTORS, ids=lambda v: v["id"])
def test_vector_request_signature_mql4(vector: dict):
    assert (
        mql4_compute_hmac(vector["license_key"], vector["expected_request_message"])
        == vector["expected_request_signature"]
    )


def test_terminal_id_is_covered_by_the_signature():
    """The whole point of v2: the terminal id cannot be swapped without the key.

    If ``terminal_id`` were merely present in the body and not in the signed
    message, anyone holding the license key could send a fresh one per request
    and ``max_activations`` would be unenforced -- the field would be decoration,
    like the old ``sha256_hash`` on releases.
    """
    vector = _case("vec-01")
    request = dict(vector["request"])
    request["terminal_id"] = "f" * len(request["terminal_id"])

    assert (
        verify_request_signature(
            request["account"],
            request["timestamp"],
            request["nonce"],
            request["server"],
            request["company"],
            request["ea_version"],
            request["terminal_id"],
            vector["license_key"],
            vector["expected_request_signature"],
        )
        is False
    )


def test_vector_build_id_excluded_from_canonical_message():
    """`build_id` is telemetry only; including it would break every existing EA."""
    plain = _case("vec-01")
    with_build_id = _case("vec-06")

    assert plain["request"]["build_id"] != with_build_id["request"]["build_id"]
    assert with_build_id["request"]["build_id"]
    assert with_build_id["expected_request_message"] == plain["expected_request_message"]
    assert with_build_id["expected_request_signature"] == plain["expected_request_signature"]


def test_vector_keys_are_account_bound():
    """A signature made with one license key must never validate another account."""
    first, second = _case("vec-01"), _case("vec-05")
    assert first["license_key"] != second["license_key"]
    assert first["request"]["account"] != second["request"]["account"]

    # Cross-wire key A with the payload signed by key B -> must fail.
    assert (
        verify_request_signature(
            second["request"]["account"],
            second["request"]["timestamp"],
            second["request"]["nonce"],
            second["request"]["server"],
            second["request"]["company"],
            second["request"]["ea_version"],
            second["request"]["terminal_id"],
            first["license_key"],
            second["expected_request_signature"],
        )
        is False
    )


# ---------------------------------------------------------------------------
# Response signature vectors
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("vector", RESPONSE_VECTORS, ids=lambda v: v["id"])
def test_vector_response_message_is_canonical(vector: dict):
    assert _canonical_response_message(vector["response"]) == vector["expected_response_message"]


@pytest.mark.parametrize("vector", RESPONSE_VECTORS, ids=lambda v: v["id"])
def test_vector_response_signature_server(vector: dict):
    response = vector["response"]
    actual = sign_response(
        response["status"],
        response["expires_at"],
        response["grace_hours"],
        response["nonce"],
        response["server_time"],
        vector["license_key"],
    )
    assert actual == vector["expected_response_signature"]


@pytest.mark.parametrize("vector", RESPONSE_VECTORS, ids=lambda v: v["id"])
def test_vector_response_signature_mql4(vector: dict):
    assert (
        mql4_compute_hmac(vector["license_key"], vector["expected_response_message"])
        == vector["expected_response_signature"]
    )


def test_vector_response_signature_detects_tampering():
    """Mutating any signed field must invalidate the digest the EA relies on."""
    vector = _case("vec-02")
    response = dict(vector["response"])
    key = vector["license_key"]

    def digest(payload: dict) -> str:
        return sign_response(
            payload["status"],
            payload["expires_at"],
            payload["grace_hours"],
            payload["nonce"],
            payload["server_time"],
            key,
        )

    assert digest(response) == vector["expected_response_signature"]

    for field, tampered_value in (
        ("status", "revoked"),
        ("expires_at", response["expires_at"] + 1),
        ("grace_hours", response["grace_hours"] + 1),
        ("server_time", response["server_time"] + 1),
    ):
        tampered = dict(response)
        tampered[field] = tampered_value
        assert digest(tampered) != vector["expected_response_signature"], (
            f"tampering with {field} went undetected"
        )


# ---------------------------------------------------------------------------
# Raw HMAC vectors (Hmac.mqh branch coverage)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("vector", HMAC_VECTORS, ids=lambda v: v["id"])
def test_vector_hmac_server(vector: dict):
    assert compute_hmac_sha256(vector["license_key"], vector["message"]) == vector["expected_hmac"]


@pytest.mark.parametrize("vector", HMAC_VECTORS, ids=lambda v: v["id"])
def test_vector_hmac_mql4(vector: dict):
    assert mql4_compute_hmac(vector["license_key"], vector["message"]) == vector["expected_hmac"]


def test_vector_hmac_mql4_port_matches_reference_implementation():
    """Belt-and-braces: the port must equal the stdlib on arbitrary inputs too."""
    samples = [
        ("k", "m"),
        ("x" * 63, "63-byte key"),
        ("x" * 64, "64-byte key"),
        ("x" * 65, "65-byte key"),
        ("x" * 200, "200-byte key"),
        ("ünïcödé-këy-ñ", "ünïcödé message"),
        ("", "empty key"),
    ]
    for key, message in samples:
        assert mql4_compute_hmac(key, message) == compute_hmac_sha256(key, message), (
            f"MQL4 HMAC port diverged from the reference for keylen={len(key)}"
        )
