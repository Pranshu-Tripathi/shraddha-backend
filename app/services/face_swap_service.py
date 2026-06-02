from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.adapters.face_swap.base import FaceSwapper
from app.adapters.storage.base import ObjectStorage
from app.core.errors import BadRequestError, NotFoundError
from app.schemas.face_swap import (
    MergeResponse,
    TemplateItem,
    TemplateListResponse,
    UploadUrlResponse,
)

_TEMPLATES_PREFIX = "templates/"
_UPLOADS_PREFIX = "uploads"
_MERGES_PREFIX = "merges"

_ALLOWED_UPLOAD_CONTENT_TYPES = {"image/jpeg", "image/png"}


class FaceSwapService:
    def __init__(
        self,
        *,
        storage: ObjectStorage,
        swapper: FaceSwapper,
        signed_url_ttl_seconds: int,
        upload_url_ttl_seconds: int = 900,
    ) -> None:
        self._storage = storage
        self._swapper = swapper
        self._signed_url_ttl = signed_url_ttl_seconds
        self._upload_ttl = upload_url_ttl_seconds

    def create_upload_url(self, *, content_type: str) -> UploadUrlResponse:
        if content_type not in _ALLOWED_UPLOAD_CONTENT_TYPES:
            raise BadRequestError(
                f"content_type must be one of {sorted(_ALLOWED_UPLOAD_CONTENT_TYPES)}"
            )
        ext = "jpg" if content_type == "image/jpeg" else "png"
        selfie_id = self._new_dated_object(_UPLOADS_PREFIX, ext)
        url = self._storage.generate_put_url(
            selfie_id,
            ttl_seconds=self._upload_ttl,
            content_type=content_type,
        )
        return UploadUrlResponse(
            selfie_id=selfie_id,
            signed_put_url=url,
            content_type=content_type,
            expires_in=self._upload_ttl,
        )

    def merge(self, *, template_id: str, selfie_id: str) -> MergeResponse:
        template_object = f"{_TEMPLATES_PREFIX}{template_id}"
        if not self._storage.exists(template_object):
            raise NotFoundError(f"template '{template_id}' not found")
        if not selfie_id.startswith(f"{_UPLOADS_PREFIX}/") or not self._storage.exists(selfie_id):
            raise BadRequestError(f"selfie '{selfie_id}' not found; upload it first")

        output_object = self._new_dated_object(_MERGES_PREFIX, "jpg")
        self._swapper.merge(
            bucket=self._storage.bucket,
            template_object=template_object,
            selfie_object=selfie_id,
            output_object=output_object,
        )
        signed_url = self._storage.generate_get_url(
            output_object,
            ttl_seconds=self._signed_url_ttl,
        )
        return MergeResponse(
            merge_id=output_object,
            signed_get_url=signed_url,
            expires_in=self._signed_url_ttl,
        )

    def list_templates(self) -> TemplateListResponse:
        objects = self._storage.list_objects(_TEMPLATES_PREFIX)
        items = [
            TemplateItem(
                id=o.name[len(_TEMPLATES_PREFIX) :],
                name=o.name[len(_TEMPLATES_PREFIX) :],
                signed_get_url=self._storage.generate_get_url(
                    o.name, ttl_seconds=self._signed_url_ttl
                ),
                expires_in=self._signed_url_ttl,
            )
            for o in objects
            if not o.name.endswith("/")
        ]
        return TemplateListResponse(items=items)

    @staticmethod
    def _new_dated_object(prefix: str, ext: str) -> str:
        now = datetime.now(UTC)
        return f"{prefix}/{now:%Y/%m/%d}/{uuid.uuid4().hex}.{ext}"
