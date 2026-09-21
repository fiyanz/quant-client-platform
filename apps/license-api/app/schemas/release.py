from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ReleaseCreate(BaseModel):
    version: str
    min_supported: str
    sha256_hash: str

class ReleaseUpdate(BaseModel):
    revoked: bool | None = None


class ReleaseResponse(ReleaseCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    revoked: bool
    created_at: datetime
