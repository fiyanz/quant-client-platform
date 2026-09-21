import time

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_license_validate_unknown(client: AsyncClient):
    req_data = {
        "account": "9999",
        "timestamp": int(time.time()),
        "nonce": "nonce123",
        "server": "Unknown",
        "company": "Company",
        "ea_version": "1.0.0",
        "signature": "sig"
    }
    resp = await client.post("/v1/license/validate", json=req_data)
    assert resp.status_code == 403
    assert resp.json()["detail"] == "License not found"
