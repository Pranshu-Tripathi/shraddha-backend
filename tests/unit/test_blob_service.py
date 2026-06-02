import pytest

from app.adapters.storage.memory import InMemoryObjectStorage
from app.core.errors import NotFoundError
from app.services.blob_service import BlobService


@pytest.fixture
def storage():
    s = InMemoryObjectStorage("assets")
    s.put("images/festival/morning.jpg", content_type="image/jpeg", size=100)
    s.put("images/festival/evening.jpg", content_type="image/jpeg", size=200)
    s.put("images/wedding/groom.jpg", content_type="image/jpeg", size=300)
    s.put("audio/ringtones/bell.mp3", content_type="audio/mpeg", size=400)
    return s


@pytest.fixture
def service(storage):
    return BlobService(storage, signed_url_ttl_seconds=900, listing_cache_ttl_seconds=60)


def test_list_returns_all_items_in_kind_with_categories(service):
    result = service.list("images")
    ids = sorted(i.id for i in result.items)
    assert ids == [
        "festival/evening.jpg",
        "festival/morning.jpg",
        "wedding/groom.jpg",
    ]
    assert result.categories == ["festival", "wedding"]


def test_list_filters_by_category(service):
    result = service.list("images", category="festival")
    assert {i.id for i in result.items} == {"festival/morning.jpg", "festival/evening.jpg"}
    assert result.categories == []


def test_list_does_not_cross_kinds(service):
    images = service.list("images")
    audio = service.list("audio")
    assert all(i.category != "ringtones" for i in images.items)
    assert all(i.category == "ringtones" for i in audio.items)


def test_item_fields_derive_correctly(service):
    item = service.list("images", category="festival").items[0]
    assert item.category == "festival"
    assert item.name.endswith(".jpg")
    assert item.signed_get_url.startswith("memory://assets/images/festival/")
    assert item.signed_url_expires_in == 900


def test_get_returns_specific_blob(service):
    item = service.get("images", "festival/morning.jpg")
    assert item.id == "festival/morning.jpg"
    assert item.size == 100


def test_get_missing_raises_not_found(service):
    with pytest.raises(NotFoundError):
        service.get("images", "festival/missing.jpg")


def test_listing_is_cached(service, storage):
    service.list("images")
    storage.put("images/festival/new.jpg")
    # cache still holds the old listing
    assert "festival/new.jpg" not in {i.id for i in service.list("images").items}


def test_cache_disabled_when_ttl_zero(storage):
    service = BlobService(storage, signed_url_ttl_seconds=900, listing_cache_ttl_seconds=0)
    service.list("images")
    storage.put("images/festival/new.jpg")
    assert "festival/new.jpg" in {i.id for i in service.list("images").items}
