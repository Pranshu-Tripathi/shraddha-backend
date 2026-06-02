from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True, slots=True)
class StoredObject:
    name: str
    size: int
    content_type: str | None
    updated: datetime | None


class ObjectStorage(Protocol):
    """Bucket-scoped object storage interface used by services.

    Implementations are bound to a single bucket at construction. Services
    depend on this protocol, never on the concrete GCS client.
    """

    bucket: str

    def list_objects(self, prefix: str) -> list[StoredObject]: ...

    def exists(self, object_name: str) -> bool: ...

    def generate_get_url(self, object_name: str, *, ttl_seconds: int) -> str: ...

    def generate_put_url(
        self,
        object_name: str,
        *,
        ttl_seconds: int,
        content_type: str,
    ) -> str: ...
