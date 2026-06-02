import pytest
from fastapi.testclient import TestClient

from app.adapters.storage.memory import InMemoryObjectStorage
from app.dependencies import get_assets_storage, get_blob_service
from app.main import create_app
from app.services.blob_service import BlobService


@pytest.fixture
def storage():
    s = InMemoryObjectStorage("assets")
    s.put("images/festival/a.jpg", content_type="image/jpeg", size=10)
    s.put("images/wedding/b.jpg", content_type="image/jpeg", size=20)
    s.put("audio/ringtones/r.mp3", content_type="audio/mpeg", size=30)
    return s


@pytest.fixture
def client(storage):
    app = create_app()
    service = BlobService(storage, signed_url_ttl_seconds=900, listing_cache_ttl_seconds=60)
    app.dependency_overrides[get_assets_storage] = lambda: storage
    app.dependency_overrides[get_blob_service] = lambda: service
    return TestClient(app)


def test_list_images_returns_items_and_categories(client):
    response = client.get("/v1/images")
    assert response.status_code == 200
    body = response.json()
    assert sorted(i["id"] for i in body["items"]) == ["festival/a.jpg", "wedding/b.jpg"]
    assert body["categories"] == ["festival", "wedding"]


def test_list_images_with_category_filters_and_omits_categories(client):
    response = client.get("/v1/images", params={"category": "festival"})
    assert response.status_code == 200
    body = response.json()
    assert [i["id"] for i in body["items"]] == ["festival/a.jpg"]
    assert body["categories"] == []


def test_get_image_returns_signed_url(client):
    response = client.get("/v1/images/festival/a.jpg")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == "festival/a.jpg"
    assert body["signed_get_url"].startswith("memory://")


def test_get_image_missing_returns_404_envelope(client):
    response = client.get("/v1/images/festival/missing.jpg")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_list_audio_uses_audio_prefix(client):
    response = client.get("/v1/audio")
    body = response.json()
    assert [i["id"] for i in body["items"]] == ["ringtones/r.mp3"]
    assert body["categories"] == ["ringtones"]
