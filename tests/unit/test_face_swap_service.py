import pytest

from app.adapters.face_swap.base import FaceSwapper
from app.adapters.storage.memory import InMemoryObjectStorage
from app.core.errors import BadRequestError, NotFoundError
from app.services.face_swap_service import FaceSwapService


class FakeSwapper(FaceSwapper):
    """Simulates the real worker by writing the output object back to storage."""

    def __init__(self, storage: InMemoryObjectStorage) -> None:
        self._storage = storage
        self.calls: list[dict] = []

    def merge(self, *, bucket, template_object, selfie_object, output_object) -> None:
        self.calls.append(
            {
                "bucket": bucket,
                "template_object": template_object,
                "selfie_object": selfie_object,
                "output_object": output_object,
            }
        )
        self._storage.put(output_object, content_type="image/jpeg")


@pytest.fixture
def storage():
    s = InMemoryObjectStorage("shraddha-face-swap")
    s.put("templates/festival.jpg", content_type="image/jpeg")
    return s


@pytest.fixture
def swapper(storage):
    return FakeSwapper(storage)


@pytest.fixture
def service(storage, swapper):
    return FaceSwapService(storage=storage, swapper=swapper, signed_url_ttl_seconds=900)


def test_create_upload_url_returns_dated_selfie_id_under_uploads(service):
    ticket = service.create_upload_url(content_type="image/jpeg")
    assert ticket.selfie_id.startswith("uploads/")
    assert ticket.selfie_id.endswith(".jpg")
    assert "method=PUT" in ticket.signed_put_url
    assert "ct=image/jpeg" in ticket.signed_put_url


def test_create_upload_url_rejects_unsupported_content_type(service):
    with pytest.raises(BadRequestError):
        service.create_upload_url(content_type="application/pdf")


def test_merge_writes_to_dated_merges_path_and_returns_signed_url(
    service, storage, swapper
):
    selfie_id = service.create_upload_url(content_type="image/jpeg").selfie_id
    storage.put(selfie_id, content_type="image/jpeg")  # simulate mobile PUT

    result = service.merge(template_id="festival.jpg", selfie_id=selfie_id)

    assert result.merge_id.startswith("merges/")
    assert result.merge_id.endswith(".jpg")
    assert "method=GET" in result.signed_get_url
    assert len(swapper.calls) == 1
    call = swapper.calls[0]
    assert call["bucket"] == "shraddha-face-swap"
    assert call["template_object"] == "templates/festival.jpg"
    assert call["selfie_object"] == selfie_id
    assert call["output_object"] == result.merge_id


def test_merge_unknown_template_raises_not_found(service, storage):
    selfie_id = service.create_upload_url(content_type="image/jpeg").selfie_id
    storage.put(selfie_id)
    with pytest.raises(NotFoundError):
        service.merge(template_id="missing.jpg", selfie_id=selfie_id)


def test_merge_unknown_selfie_raises_bad_request(service):
    with pytest.raises(BadRequestError):
        service.merge(template_id="festival.jpg", selfie_id="uploads/2026/06/02/ghost.jpg")


def test_merge_rejects_selfie_outside_uploads_prefix(service, storage):
    storage.put("not-an-upload.jpg")
    with pytest.raises(BadRequestError):
        service.merge(template_id="festival.jpg", selfie_id="not-an-upload.jpg")


def test_list_templates_returns_signed_urls(service, storage):
    storage.put("templates/wedding.jpg")
    response = service.list_templates()
    ids = sorted(t.id for t in response.items)
    assert ids == ["festival.jpg", "wedding.jpg"]
    for t in response.items:
        assert t.signed_get_url.startswith("memory://shraddha-face-swap/templates/")
