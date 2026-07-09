def test_register_returns_authenticated_stub(client):
    response = client.post("/v1/auth/register", json={"phone": "9876543210"})

    assert response.status_code == 200
    assert response.json() == {
        "token": "server-issued-token",
        "phone": "9876543210",
        "subscription": "active",
        "expires_at": None,
    }
