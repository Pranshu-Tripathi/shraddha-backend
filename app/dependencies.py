from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from app.adapters.storage.base import ObjectStorage
from app.adapters.storage.gcs import GCSObjectStorage
from app.config import Settings, get_settings
from app.services.blob_service import BlobService

SettingsDep = Annotated[Settings, Depends(get_settings)]


@lru_cache(maxsize=1)
def _assets_storage(settings: Settings) -> ObjectStorage:
    return GCSObjectStorage(
        bucket=settings.gcs_assets_bucket,
        service_account_email=settings.service_account_email,
    )


@lru_cache(maxsize=1)
def _face_swap_storage(settings: Settings) -> ObjectStorage:
    return GCSObjectStorage(
        bucket=settings.gcs_faceswap_bucket,
        service_account_email=settings.service_account_email,
    )


def get_assets_storage(settings: SettingsDep) -> ObjectStorage:
    return _assets_storage(settings)


def get_face_swap_storage(settings: SettingsDep) -> ObjectStorage:
    return _face_swap_storage(settings)


AssetsStorageDep = Annotated[ObjectStorage, Depends(get_assets_storage)]
FaceSwapStorageDep = Annotated[ObjectStorage, Depends(get_face_swap_storage)]


@lru_cache(maxsize=1)
def _blob_service(storage: ObjectStorage, ttl: int, cache_ttl: int) -> BlobService:
    return BlobService(
        storage,
        signed_url_ttl_seconds=ttl,
        listing_cache_ttl_seconds=cache_ttl,
    )


def get_blob_service(
    settings: SettingsDep,
    storage: AssetsStorageDep,
) -> BlobService:
    return _blob_service(
        storage,
        settings.signed_url_ttl_seconds,
        settings.listing_cache_ttl_seconds,
    )


BlobServiceDep = Annotated[BlobService, Depends(get_blob_service)]
