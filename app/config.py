from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    env: Literal["dev", "staging", "prod"] = "dev"
    log_level: str = "INFO"

    gcs_assets_bucket: str = Field(default="shraddha-assets")
    gcs_faceswap_bucket: str = Field(default="shraddha-face-swap")

    signed_url_ttl_seconds: int = Field(default=900, ge=60, le=3600)
    listing_cache_ttl_seconds: int = Field(default=60, ge=0, le=600)

    face_swap_service_url: str | None = None

    service_account_email: str | None = None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
