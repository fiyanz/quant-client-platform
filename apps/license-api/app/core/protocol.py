"""Canonical, wire-level constants for License Validation Protocol v1.

The values here are what the MT4 EA actually sees on the network. They are kept
separate from the internal vocabulary persisted in the database (``LicenseStatus``)
so that renaming an internal status can never silently break deployed EA builds.

See ``docs/protocol.md`` for the normative specification.
"""

# --- Response status vocabulary (docs/protocol.md -> "Status Values") ---
STATUS_VALID = "valid"
STATUS_EXPIRED = "expired"
STATUS_SUSPENDED = "suspended"
STATUS_REVOKED = "revoked"
STATUS_VERSION_TOO_OLD = "version_too_old"
STATUS_NOT_STARTED = "not_started"

# Internal/domain status -> wire status. Keys are plain strings on purpose: the
# model layer stores ``str`` columns, and ``LicenseStatus`` is a ``str`` enum, so
# both hash and compare equal to these literals.
_WIRE_STATUS_BY_INTERNAL = {
    "active": STATUS_VALID,
    "expired": STATUS_EXPIRED,
    "suspended": STATUS_SUSPENDED,
    "revoked": STATUS_REVOKED,
    "rejected": STATUS_VERSION_TOO_OLD,
    "not_started": STATUS_NOT_STARTED,
}

# --- Request constraints ---
MIN_NONCE_LENGTH = 12
DEFAULT_MIN_EA_VERSION = "1.0.0"

# --- Transport ---
# Protocol v1 carries the request signature in this header. The JSON body keeps
# a `signature` field as a fallback for clients that cannot set custom headers.
SIGNATURE_HEADER = "X-Signature"


# Every wire status the API can emit, derived from the mapping above so this
# list can never drift out of sync with it. Tests use it to assert that the
# protocol vectors in docs/protocol/test-vectors.json cover all of them.
WIRE_STATUSES = frozenset(_WIRE_STATUS_BY_INTERNAL.values())


def to_wire_status(internal_status: str) -> str:
    """Translate an internal license status into the protocol v1 wire value.

    Unknown values are passed through unchanged so that a newly added internal
    status surfaces visibly in the EA log instead of being silently downgraded
    to "valid".
    """
    return _WIRE_STATUS_BY_INTERNAL.get(internal_status, internal_status)


def parse_version(value: object) -> list[int] | None:
    """Parse a dotted version into integers, tolerating a non-numeric suffix.

    Returns None when a component has no leading digits, which callers treat as
    "cannot be trusted". A leading ``v`` is *not* accepted: the admin dashboard
    displays versions with a ``v`` prefix, and silently accepting it lets a
    display convention leak into stored data and break enforcement.
    """
    parts: list[int] = []
    for chunk in str(value).split("."):
        digits = ""
        for char in chunk:
            if not char.isdigit():
                break
            digits += char
        if not digits:
            return None
        parts.append(int(digits))
    return parts


def compare_version(installed: object, minimum: object) -> bool:
    """True when ``installed`` >= ``minimum``.

    Fails **closed** for a client that reports an unparseable version: a
    malformed build tag must not bypass min_version enforcement.
    """
    parts_1 = parse_version(installed)
    parts_2 = parse_version(minimum)
    if parts_1 is None or parts_2 is None:
        return False
    return parts_1 >= parts_2


def is_valid_version(value: str) -> bool:
    """Strict check for operator-entered version strings.

    Deliberately narrower than :func:`parse_version`: this guards data entry,
    so it rejects a leading ``v``, requires at least ``N.N``, and allows only
    ``N.N[.N][-suffix]``.
    """
    if not value or len(value) > 32:
        return False
    if value[0] not in "0123456789":
        return False
    if "-" in value:
        head, _, suffix = value.partition("-")
        if not suffix or not all(c.isalnum() or c in ".-" for c in suffix):
            return False
        value = head
    segments = value.split(".")
    if not 2 <= len(segments) <= 3:
        return False
    return all(segment.isdigit() for segment in segments)