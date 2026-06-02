from fastapi import APIRouter

from app.dependencies import FaceSwapServiceDep
from app.schemas.face_swap import (
    MergeRequest,
    MergeResponse,
    TemplateListResponse,
    UploadUrlRequest,
    UploadUrlResponse,
)

router = APIRouter(prefix="/face-swap", tags=["face-swap"])


@router.get("/templates", response_model=TemplateListResponse)
def list_templates(service: FaceSwapServiceDep) -> TemplateListResponse:
    return service.list_templates()


@router.post("/upload-url", response_model=UploadUrlResponse)
def create_upload_url(
    body: UploadUrlRequest,
    service: FaceSwapServiceDep,
) -> UploadUrlResponse:
    return service.create_upload_url(content_type=body.content_type)


@router.post("/merge", response_model=MergeResponse)
def merge(
    body: MergeRequest,
    service: FaceSwapServiceDep,
) -> MergeResponse:
    return service.merge(template_id=body.template_id, selfie_id=body.selfie_id)
