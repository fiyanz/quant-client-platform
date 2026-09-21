from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AccountBase(BaseModel):
    account_number: str
    broker_server: str
    account_type: str
    ib_verified: bool = False
    client_id: int

class AccountCreate(AccountBase):
    pass

class AccountUpdate(BaseModel):
    account_type: str | None = None
    ib_verified: bool | None = None

class AccountResponse(AccountBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
