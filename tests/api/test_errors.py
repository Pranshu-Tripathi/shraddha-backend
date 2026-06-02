import pytest
from fastapi.testclient import TestClient

from app.core.errors import BadRequestError, NotFoundError, UpstreamError
from app.main import create_app


@pytest.fixture
def client_with_error_routes():
    app = create_app()

    @app.get("/_test/not-found")
    def _nf():
        raise NotFoundError("nope", details={"id": "x"})

    @app.get("/_test/bad")
    def _bad():
        raise BadRequestError("bad input")

    @app.get("/_test/upstream")
    def _up():
        raise UpstreamError("gcs down")

    @app.get("/_test/boom")
    def _boom():
        raise RuntimeError("kaboom")

    return TestClient(app, raise_server_exceptions=False)


def test_not_found_error_maps_to_404_with_envelope(client_with_error_routes):
    response = client_with_error_routes.get("/_test/not-found")
    assert response.status_code == 404
    body = response.json()
    assert body == {"error": {"code": "not_found", "message": "nope", "details": {"id": "x"}}}


def test_bad_request_error_maps_to_400(client_with_error_routes):
    response = client_with_error_routes.get("/_test/bad")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"


def test_upstream_error_maps_to_502(client_with_error_routes):
    response = client_with_error_routes.get("/_test/upstream")
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "upstream_error"


def test_unhandled_exception_returns_generic_500(client_with_error_routes):
    response = client_with_error_routes.get("/_test/boom")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "kaboom" not in response.text
