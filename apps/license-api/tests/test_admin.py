import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_admin_register(client: AsyncClient):
    resp = await client.post("/admin/auth/register", json={"username": "admin", "password": "password"})
    assert resp.status_code == 200
    assert "access_token" in resp.json()
