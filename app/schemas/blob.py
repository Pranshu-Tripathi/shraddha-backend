from datetime import datetime

from pydantic import BaseModel, Field


class BlobItem(BaseModel):
    id: str = Field(description="Opaque id, e.g. 'festival/morning.jpg'. Pass back to GET /{kind}/{id}.")
    category: str = Field(description="Tag derived from the first folder under the kind prefix.")
    name: str = Field(description="Filename within the category, e.g. 'morning.jpg'.")
    content_type: str | None = None
    size: int = 0
    updated: datetime | None = None
    signed_get_url: str
    signed_url_expires_in: int


class BlobListing(BaseModel):
    items: list[BlobItem]
    categories: list[str] = Field(
        default_factory=list,
        description="All categories present in this kind. Populated only on unfiltered listings.",
    )
