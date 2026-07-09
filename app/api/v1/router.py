from fastapi import APIRouter

from app.api.v1 import audio, auth, face_swap, images

v1_router = APIRouter(prefix="/v1")
v1_router.include_router(auth.router)
v1_router.include_router(images.router)
v1_router.include_router(audio.router)
v1_router.include_router(face_swap.router)
