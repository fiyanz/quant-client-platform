import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_admin_full_workflow(client: AsyncClient):
    # 1. Register admin
    reg_resp = await client.post("/admin/auth/register", json={"username": "superadmin", "password": "securepassword"})
    assert reg_resp.status_code == 200
    token = reg_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Login check
    login_resp = await client.post("/admin/auth/login", json={"username": "superadmin", "password": "securepassword"})
    assert login_resp.status_code == 200
    assert "access_token" in login_resp.json()

    # 3. Create client
    client_resp = await client.post("/admin/clients", json={"name": "John Doe", "contact": "john@example.com"}, headers=headers)
    assert client_resp.status_code == 200
    client_id = client_resp.json()["id"]

    # 4. Create account
    account_resp = await client.post("/admin/accounts", json={
        "account_number": "12345678",
        "broker_server": "ValburyAsia-Live",
        "account_type": "real",
        "ib_verified": True,
        "client_id": client_id
    }, headers=headers)
    assert account_resp.status_code == 200
    account_id = account_resp.json()["id"]

    # 5. Issue License (Monthly 3 months)
    license_resp = await client.post("/admin/licenses", json={
        "account_id": account_id,
        "duration_type": "monthly",
        "duration_value": 3
    }, headers=headers)
    assert license_resp.status_code == 200
    lic_data = license_resp.json()
    assert lic_data["status"] == "active"
    assert lic_data["key"].startswith("sk_live_")
    license_id = lic_data["id"]

    # 6. Renew License (extend by 1 year)
    renew_resp = await client.post(f"/admin/licenses/{license_id}/renew", json={
        "duration_type": "yearly",
        "duration_value": 1
    }, headers=headers)
    assert renew_resp.status_code == 200
    assert renew_resp.json()["duration_type"] == "yearly"

    # 7. Dashboard Stats
    stats_resp = await client.get("/admin/dashboard/stats", headers=headers)
    assert stats_resp.status_code == 200
    stats = stats_resp.json()
    assert stats["activeLicenses"] >= 1
    assert stats["totalClients"] >= 1

    # 8. Logs endpoint
    logs_resp = await client.get("/admin/logs", headers=headers)
    assert logs_resp.status_code == 200
    assert "items" in logs_resp.json()
