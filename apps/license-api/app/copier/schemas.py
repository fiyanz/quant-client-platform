"""Wire shapes for the copier service.

The field names here are part of the wire protocol and are mirrored in the MQL
clients. Changing one without changing the other breaks copy trading silently --
a slave that cannot parse a signal simply does nothing, which looks like a quiet
market rather than a bug.
"""

from pydantic import BaseModel, Field, field_validator


class SignalPublish(BaseModel):
    """A trade instruction from a master."""

    signal_key: str = Field(min_length=8, max_length=64)
    action: str = Field(pattern="^(open|close|modify)$")
    symbol: str = Field(min_length=3, max_length=32)
    magic: int = Field(default=0, ge=0)
    volume: float = Field(default=0.01, gt=0, le=1000)
    # Absolute prices. A distance would not survive the crossing: the slave may
    # have a different point size, spread and digits on the same symbol name.
    sl: float | None = Field(default=None, ge=0)
    tp: float | None = Field(default=None, ge=0)
    comment: str | None = Field(default=None, max_length=64)
    # The master's clock, in seconds. Judged for staleness against the slave's own
    # limit, so it has to be when the trade happened and not when it arrived.
    sent_at: int = Field(gt=0)

    @field_validator("symbol")
    @classmethod
    def _normalise_symbol(cls, value: str) -> str:
        """Trim and upper-case the root, but keep a broker suffix as written.

        Upper-casing the whole string turns XAUUSDm into XAUUSDM, which MT5 treats
        as a different symbol that does not exist, so the slave would fail to open
        the position the signal describes. Exness and most MT5 brokers treat the
        base as case-insensitive and the suffix as meaningful, so only the part
        before the first suffix marker is normalised.
        """
        trimmed = value.strip()
        if not trimmed:
            return trimmed
        # Split on the first explicit separator (".", "_", "-") and keep the rest
        # verbatim.
        for marker in (".", "_", "-"):
            idx = trimmed.find(marker)
            if idx > 0:
                return trimmed[:idx].upper() + trimmed[idx:]
        # No separator: the suffix is a trailing run of letters on an otherwise
        # uppercase base, which is how Exness writes XAUUSDm and GOLDm. Upper-case
        # the alphabetic root, preserve the short lowercase tail.
        i = len(trimmed)
        while i > 0 and not trimmed[i - 1].isdigit():
            i -= 1
        return trimmed[:i].upper() + trimmed[i:]


class SignalOut(BaseModel):
    id: int
    signal_key: str
    action: str
    symbol: str
    magic: int
    volume: float
    sl: float | None
    tp: float | None
    comment: str | None
    sent_at: int


class SignalsResponse(BaseModel):
    """Signals newer than the cursor, plus the cursor to send back next time."""

    cursor: int
    signals: list[SignalOut]


class PublishResponse(BaseModel):
    status: str
    # False when the key was already present. A master retrying after a timeout
    # gets 200 rather than an error, because the signal it wanted stored is stored.
    created: bool
