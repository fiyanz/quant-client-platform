from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ClientBase(BaseModel):
    name: str
    contact: str

class ClientCreate(ClientBase):
    pass

class ClientUpdate(ClientBase):
    name: str | None = None
    contact: str | None = None

class ClientResponse(ClientBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime
