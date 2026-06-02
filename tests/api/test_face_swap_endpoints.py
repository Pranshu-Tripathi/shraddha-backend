import pytest
from fastapi.testclient import TestClient

from app.adapters.face_swap.base import FaceSwapper
from app.adapters.storage.memory import InMemoryObjectStorage
from app.dependencies import (
    get_face_swap_service,
    get_face_swap_storage,
    get_face_swapper,
)
from app.main import create_app
from app.services.face_swap_service import FaceSwapService


class _FakeSwapper(FaceSwapper):
    def __init__(self, storage: InMemoryObjectStorage) -> None:
        self._storage = storage

    def merge(self, *, bucket, template_object, selfie_object, output_object) -> None:
        self._storage.put(output_object, content_type="image/jpeg")


@pytest.fixture
def storage():
    s = InMemoryObjectStorage("shraddha-face-swap")
    s.put("templates/festival.jpg", content_type="image/jpeg")
    return s


@pytest.fixture
def client(storage):
    swapper = _FakeSwapper(storage)
    service = FaceSwapService(storage=storage, swapper=swapper, signed_url_ttl_seconds=900)
    app = create_app()
    app.dependency_overrides[get_face_swap_storage] = lambda: storage
    app.dependency_overrides[get_face_swapper] = lambda: swapper
    app.dependency_overrides[get_face_swap_service] = lambda: service
    return TestClient(app)


def test_list_templates_endpoint(client):
    response = client.get("/v1/face-swap/templates")
    assert response.status_code == 200
    items = response.json()["items"]
    assert [t["id"] for t in items] == ["festival.jpg"]


def test_upload_url_endpoint_returns_put_url_and_selfie_id(client):
    response = client.post("/v1/face-swap/upload-url", json={"content_type": "image/jpeg"})
    assert response.status_code == 200
    body = response.json()
    assert body["selfie_id"].startswith("uploads/")
    assert "method=PUT" in body["signed_put_url"]


def test_upload_url_endpoint_validates_content_type(client):
    response = client.post("/v1/face-swap/upload-url", json={"content_type": "text/plain"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"


def test_merge_endpoint_happy_path(client, storage):
    ticket = client.post(
        "/v1/face-swap/upload-url", json={"content_type": "image/jpeg"}
    ).json()
    storage.put(ticket["selfie_id"], content_type="image/jpeg")

    response = client.post(
        "/v1/face-swap/merge",
        json={"template_id": "festival.jpg", "selfie_id": ticket["selfie_id"]},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["merge_id"].startswith("merges/")
    assert "method=GET" in body["signed_get_url"]


def test_merge_endpoint_missing_template_returns_404(client, storage):
    ticket = client.post(
        "/v1/face-swap/upload-url", json={"content_type": "image/jpeg"}
    ).json()
    storage.put(ticket["selfie_id"])
    response = client.post(
        "/v1/face-swap/merge",
        json={"template_id": "missing.jpg", "selfie_id": ticket["selfie_id"]},
    )
    assert response.status_code == 404
