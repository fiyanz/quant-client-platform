from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# MT4 account numbers are normally digits, but some brokers prefix them
# (e.g. "EU1234567"), and the EA sends whatever AccountInfoInteger() yields.
#
# `strip_whitespace` must live in StringConstraints rather than a
# `field_validator`: Pydantic v2 applies field constraints to the raw value
# first, so an "after" validator that strips would run too late and reject
# " 12345 " on the pattern before ever cleaning it.
AccountNumber = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=3,
        max_length=32,
        pattern=r"^[A-Za-z0-9._-]+$",
    ),
]
# Broker server names such as "ValburyAsia-Live" or "ICMarkets-Live08" -- but
# real brokers also use spaces ("XM-Standard-Real 20", "ICMarkets-Real 3"), so a
# space is allowed inside the name. Leading/trailing spaces are still stripped,
# which covers the admin pasting a value with stray whitespace.
BrokerServer = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=2,
        max_length=128,
        pattern=r"^[A-Za-z0-9._\- ]+$",
    ),
]

AccountType = Literal["real", "demo"]


class AccountBase(BaseModel):
    # Clients may use any broker; the licence is bound to the account number and
    # the broker server reported by the terminal, nothing else.
    account_number: AccountNumber
    broker_server: BrokerServer
    account_type: AccountType = "real"
    client_id: int = Field(ge=1)

class AccountCreate(AccountBase):
    pass

class AccountUpdate(BaseModel):
    account_type: AccountType | None = None

class AccountResponse(AccountBase):
    model_config = ConfigDict(from_attributes=True)

    # The admin table used to show the raw client_id here, which told the
    # operator nothing they could act on.
    client_name: str | None = None
    id: int
    created_at: datetime
