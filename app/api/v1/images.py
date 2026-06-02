from fastapi import APIRouter, Query

from app.dependencies import BlobServiceDep
from app.schemas.blob import BlobItem, BlobListing

router = APIRouter(prefix="/images", tags=["images"])

_KIND = "images"


@router.get("", response_model=BlobListing)
def list_images(
    service: BlobServiceDep,
    category: str | None = Query(default=None, description="Filter by category (folder name)."),
) -> BlobListing:
    return service.list(_KIND, category=category)


@router.get("/{blob_id:path}", response_model=BlobItem)
def get_image(blob_id: str, service: BlobServiceDep) -> BlobItem:
    return service.get(_KIND, blob_id)
