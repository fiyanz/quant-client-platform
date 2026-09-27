from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# `duration_type` used to be a free-form string. A typo such as "monthely" fell
# through every branch of calculate_expiry(), which then returned `starts_at`
# unchanged -- silently producing a license that was already expired the moment
# it was issued. Constrain it at the edge instead.
DurationType = Literal["daily", "monthly", "yearly"]

MIN_DURATION_VALUE = 1
MAX_DURATION_VALUE = 365

DurationValue = Annotated[int, Field(ge=MIN_DURATION_VALUE, le=MAX_DURATION_VALUE)]


class LicenseCreate(BaseModel):
    account_id: int = Field(ge=1)
    duration_type: DurationType
    duration_value: DurationValue

class LicenseUpdate(BaseModel):
    status: Literal["active", "suspended", "revoked"] | None = None

class LicenseRenew(BaseModel):
    duration_type: DurationType
    duration_value: DurationValue


class LicenseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    key: str
    status: str
    duration_type: str
    duration_value: int
    starts_at: datetime
    expires_at: datetime
    max_activations: int
    created_at: datetime
    updated_at: datetime

class ValidateRequest(BaseModel):
    account: str
    timestamp: int
    nonce: str
    server: str
    company: str
    ea_version: str
    # Protocol v1 carries the signature in the `X-Signature` header. The body field
    # is kept as an optional fallback for clients that cannot set custom headers.
    signature: str | None = None

    @field_validator("account", mode="before")
    @classmethod
    def _coerce_account_to_str(cls, value: object) -> object:
        # MQL4 emits `account` as a bare JSON number (AccountInfoInteger), and
        # Pydantic v2 will not coerce int -> str implicitly.
        if isinstance(value, bool):
            raise TypeError("account must be a numeric or string account number")
        if isinstance(value, int):
            return str(value)
        return value

class ValidateResponse(BaseModel):
    status: str
    expires_at: int
    grace_hours: int
    nonce: str
    server_time: int
    signature: str
    min_version: str | None = None
    kill_switch: bool | None = None
