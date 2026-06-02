def test_healthz_returns_ok(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_returns_ok(client):
    response = client.get("/readyz")
    assert response.status_code == 200


def test_request_id_round_trip_uses_inbound_header(client):
    response = client.get("/healthz", headers={"X-Request-Id": "abc-123"})
    assert response.headers["X-Request-Id"] == "abc-123"


def test_request_id_generated_when_missing(client):
    response = client.get("/healthz")
    assert response.headers.get("X-Request-Id")
