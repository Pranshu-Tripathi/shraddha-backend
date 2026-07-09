from fastapi import APIRouter

from app.schemas.auth import RegisterRequest, RegisterResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=RegisterResponse)
def register(body: RegisterRequest) -> RegisterResponse:
    return RegisterResponse(
        token="server-issued-token",
        phone=body.phone,
        subscription="active",
        expires_at=None,
    )
