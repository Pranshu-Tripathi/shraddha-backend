import pytest

from app.adapters.storage.memory import InMemoryObjectStorage
from app.core.errors import NotFoundError


def test_list_objects_filters_by_prefix_and_sorts():
    s = InMemoryObjectStorage("b")
    s.put("images/cat/2.jpg")
    s.put("images/cat/1.jpg")
    s.put("images/dog/3.jpg")
    s.put("audio/ring/4.mp3")

    cat = [o.name for o in s.list_objects("images/cat/")]
    images = [o.name for o in s.list_objects("images/")]

    assert cat == ["images/cat/1.jpg", "images/cat/2.jpg"]
    assert images == [
        "images/cat/1.jpg",
        "images/cat/2.jpg",
        "images/dog/3.jpg",
    ]


def test_list_objects_with_empty_prefix_returns_all():
    s = InMemoryObjectStorage("b")
    s.put("a")
    s.put("b")
    assert [o.name for o in s.list_objects("")] == ["a", "b"]


def test_exists_reflects_put():
    s = InMemoryObjectStorage("b")
    assert not s.exists("k")
    s.put("k")
    assert s.exists("k")


def test_generate_get_url_for_missing_object_raises_not_found():
    s = InMemoryObjectStorage("b")
    with pytest.raises(NotFoundError):
        s.generate_get_url("missing", ttl_seconds=60)


def test_generate_get_url_encodes_parameters():
    s = InMemoryObjectStorage("assets")
    s.put("images/x.jpg")
    url = s.generate_get_url("images/x.jpg", ttl_seconds=900)
    assert url == "memory://assets/images/x.jpg?method=GET&ttl=900"


def test_generate_put_url_does_not_require_object_to_exist():
    s = InMemoryObjectStorage("uploads")
    url = s.generate_put_url("u/1.jpg", ttl_seconds=600, content_type="image/jpeg")
    assert url == "memory://uploads/u/1.jpg?method=PUT&ttl=600&ct=image/jpeg"
