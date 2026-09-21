from datetime import datetime

from pydantic import BaseModel, ConfigDict


class LicenseCreate(BaseModel):
    account_id: int
    duration_type: str
    duration_value: int

class LicenseUpdate(BaseModel):
    status: str | None = None

class LicenseRenew(BaseModel):
    duration_type: str
    duration_value: int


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
    signature: str

class ValidateResponse(BaseModel):
    status: str
    expires_at: int
    grace_hours: int
    nonce: str
    server_time: int
    signature: str
    min_version: str | None = None
    kill_switch: bool | None = None
