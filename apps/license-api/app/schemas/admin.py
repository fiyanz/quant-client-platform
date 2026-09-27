from pydantic import BaseModel, Field, field_validator

MIN_PASSWORD_LENGTH = 12
MIN_USERNAME_LENGTH = 3


class AdminLogin(BaseModel):
    username: str
    password: str


class AdminToken(BaseModel):
    access_token: str
    token_type: str = "bearer"


class LogoutResponse(BaseModel):
    status: str
    message: str


class AdminCreate(BaseModel):
    username: str = Field(min_length=MIN_USERNAME_LENGTH, max_length=64)
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)

    @field_validator("username")
    @classmethod
    def _normalise_username(cls, value: str) -> str:
        return value.strip()
