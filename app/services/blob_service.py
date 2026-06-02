from __future__ import annotations

import time
from dataclasses import dataclass

from app.adapters.storage.base import ObjectStorage, StoredObject
from app.core.errors import NotFoundError
from app.schemas.blob import BlobItem, BlobListing


@dataclass(frozen=True, slots=True)
class _CacheEntry:
    expires_at: float
    objects: list[StoredObject]


class BlobService:
    """Lists and signs URLs for images/audio living under a `kind` prefix.

    `kind` is the top-level folder (e.g. 'images', 'audio'). The first
    subfolder under that is treated as the category tag — there is no
    separate metadata store. See discuss/architecture.md §8.
    """

    def __init__(
        self,
        storage: ObjectStorage,
        *,
        signed_url_ttl_seconds: int,
        listing_cache_ttl_seconds: int,
    ) -> None:
        self._storage = storage
        self._signed_url_ttl = signed_url_ttl_seconds
        self._cache_ttl = listing_cache_ttl_seconds
        self._cache: dict[str, _CacheEntry] = {}

    def list(self, kind: str, *, category: str | None = None) -> BlobListing:
        objects = self._list_kind(kind)

        if category is not None:
            prefix = f"{kind}/{category}/"
            items = [self._to_item(o, kind) for o in objects if o.name.startswith(prefix)]
            return BlobListing(items=items, categories=[])

        items = [self._to_item(o, kind) for o in objects]
        categories = sorted({i.category for i in items if i.category})
        return BlobListing(items=items, categories=categories)

    def get(self, kind: str, blob_id: str) -> BlobItem:
        object_name = f"{kind}/{blob_id}"
        for o in self._list_kind(kind):
            if o.name == object_name:
                return self._to_item(o, kind)
        raise NotFoundError(f"{kind} '{blob_id}' not found")

    def _list_kind(self, kind: str) -> list[StoredObject]:
        prefix = f"{kind}/"
        now = time.monotonic()
        entry = self._cache.get(prefix)
        if entry and entry.expires_at > now:
            return entry.objects

        objects = [o for o in self._storage.list_objects(prefix) if not o.name.endswith("/")]
        if self._cache_ttl > 0:
            self._cache[prefix] = _CacheEntry(expires_at=now + self._cache_ttl, objects=objects)
        return objects

    def _to_item(self, obj: StoredObject, kind: str) -> BlobItem:
        relative = obj.name[len(kind) + 1 :]
        category, _, name = relative.partition("/")
        if not name:
            category, name = "", relative
        return BlobItem(
            id=relative,
            category=category,
            name=name,
            content_type=obj.content_type,
            size=obj.size,
            updated=obj.updated,
            signed_get_url=self._storage.generate_get_url(
                obj.name, ttl_seconds=self._signed_url_ttl
            ),
            signed_url_expires_in=self._signed_url_ttl,
        )
