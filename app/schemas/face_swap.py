from pydantic import BaseModel, Field


class UploadUrlRequest(BaseModel):
    content_type: str = Field(default="image/jpeg")


class UploadUrlResponse(BaseModel):
    selfie_id: str = Field(description="Opaque id; pass back in POST /merge.")
    signed_put_url: str
    content_type: str
    expires_in: int


class MergeRequest(BaseModel):
    template_id: str = Field(description="Template filename under templates/ in the face-swap bucket.")
    selfie_id: str = Field(description="Selfie id returned by POST /upload-url.")


class MergeResponse(BaseModel):
    merge_id: str
    signed_get_url: str
    expires_in: int


class TemplateItem(BaseModel):
    id: str
    name: str
    signed_get_url: str
    expires_in: int


class TemplateListResponse(BaseModel):
    items: list[TemplateItem]
