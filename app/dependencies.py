from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from app.adapters.face_swap.base import FaceSwapper
from app.adapters.face_swap.http_client import HTTPFaceSwapper
from app.adapters.storage.base import ObjectStorage
from app.adapters.storage.gcs import GCSObjectStorage
from app.config import Settings, get_settings
from app.core.errors import AppError
from app.services.blob_service import BlobService
from app.services.face_swap_service import FaceSwapService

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


@lru_cache(maxsize=1)
def _face_swapper(service_url: str) -> FaceSwapper:
    return HTTPFaceSwapper(service_url)


def get_face_swapper(settings: SettingsDep) -> FaceSwapper:
    if not settings.face_swap_service_url:
        raise AppError("FACE_SWAP_SERVICE_URL is not configured")
    return _face_swapper(settings.face_swap_service_url)


@lru_cache(maxsize=1)
def _face_swap_service(
    storage: ObjectStorage, swapper: FaceSwapper, signed_url_ttl: int
) -> FaceSwapService:
    return FaceSwapService(
        storage=storage,
        swapper=swapper,
        signed_url_ttl_seconds=signed_url_ttl,
    )


def get_face_swap_service(
    settings: SettingsDep,
    storage: FaceSwapStorageDep,
    swapper: Annotated[FaceSwapper, Depends(get_face_swapper)],
) -> FaceSwapService:
    return _face_swap_service(storage, swapper, settings.signed_url_ttl_seconds)


FaceSwapServiceDep = Annotated[FaceSwapService, Depends(get_face_swap_service)]
