from datetime import UTC, datetime

from app.adapters.storage.base import ObjectStorage, StoredObject
from app.core.errors import NotFoundError


class InMemoryObjectStorage(ObjectStorage):
    """In-memory ObjectStorage used by tests and local dev.

    Signed URLs are opaque, deterministic strings so tests can assert on them.
    """

    def __init__(self, bucket: str) -> None:
        self.bucket = bucket
        self._objects: dict[str, StoredObject] = {}

    def put(
        self,
        name: str,
        *,
        size: int = 0,
        content_type: str | None = "application/octet-stream",
    ) -> None:
        self._objects[name] = StoredObject(
            name=name,
            size=size,
            content_type=content_type,
            updated=datetime.now(UTC),
        )

    def list_objects(self, prefix: str) -> list[StoredObject]:
        return sorted(
            (o for n, o in self._objects.items() if n.startswith(prefix)),
            key=lambda o: o.name,
        )

    def exists(self, object_name: str) -> bool:
        return object_name in self._objects

    def generate_get_url(self, object_name: str, *, ttl_seconds: int) -> str:
        if object_name not in self._objects:
            raise NotFoundError(f"object {object_name!r} not in bucket {self.bucket!r}")
        return f"memory://{self.bucket}/{object_name}?method=GET&ttl={ttl_seconds}"

    def generate_put_url(
        self,
        object_name: str,
        *,
        ttl_seconds: int,
        content_type: str,
    ) -> str:
        return (
            f"memory://{self.bucket}/{object_name}"
            f"?method=PUT&ttl={ttl_seconds}&ct={content_type}"
        )
