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
        # Brokers pad symbol names in different ways; comparing them raw made a
        # signal addressed to "XAUUSD.m" invisible to a slave watching "XAUUSDm".
        return value.strip().upper()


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
