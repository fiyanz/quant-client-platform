from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator

from app.core.protocol import is_valid_version

_VERSION_HELP = (
    "Format versi: N.N atau N.N.N, opsional suffiks platform "
    "(contoh: 3.20 atau 3.20-mt5). Jangan pakai huruf 'v' di depan -- "
    "nilai ini dibandingkan langsung dengan versi yang dilaporkan EA."
)


def _validate_version_field(value: str) -> str:
    value = value.strip()
    if not is_valid_version(value):
        raise ValueError(_VERSION_HELP)
    return value


class _ReleaseFields(BaseModel):
    """Shared shape, no validation.

    Used by the response model on purpose: a legacy row with a malformed
    version must still be returned so the operator can see and fix it. If the
    response validated too, the dashboard would instead fail to render and the
    bad row would be invisible.
    """

    version: str
    min_supported: str
    sha256_hash: str


class ReleaseCreate(_ReleaseFields):
    @field_validator("version", "min_supported")
    @classmethod
    def _check_version(cls, value: str) -> str:
        return _validate_version_field(value)

class ReleaseUpdate(BaseModel):
    revoked: bool | None = None

class ReleaseResponse(_ReleaseFields):
    model_config = ConfigDict(from_attributes=True)

    id: int
    revoked: bool
    created_at: datetime
