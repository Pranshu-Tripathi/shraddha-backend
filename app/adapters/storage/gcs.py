import logging
from datetime import timedelta

import google.auth
import google.auth.transport.requests
from google.api_core.exceptions import GoogleAPIError, NotFound
from google.cloud import storage

from app.adapters.storage.base import ObjectStorage, StoredObject
from app.core.errors import UpstreamError

logger = logging.getLogger(__name__)


class GCSObjectStorage(ObjectStorage):
    def __init__(self, bucket: str, *, service_account_email: str | None = None) -> None:
        self.bucket = bucket
        self._sa_email = service_account_email
        self._client: storage.Client | None = None
        self._credentials = None

    def _ensure_client(self) -> storage.Client:
        if self._client is None:
            self._client = storage.Client()
        return self._client

    def list_objects(self, prefix: str) -> list[StoredObject]:
        client = self._ensure_client()
        try:
            blobs = client.list_blobs(self.bucket, prefix=prefix)
            return [
                StoredObject(
                    name=b.name,
                    size=b.size or 0,
                    content_type=b.content_type,
                    updated=b.updated,
                )
                for b in blobs
            ]
        except GoogleAPIError as e:
            raise UpstreamError(f"gcs list failed for {self.bucket}/{prefix}") from e

    def exists(self, object_name: str) -> bool:
        client = self._ensure_client()
        try:
            return client.bucket(self.bucket).blob(object_name).exists()
        except GoogleAPIError as e:
            raise UpstreamError(f"gcs exists check failed for {object_name}") from e

    def generate_get_url(self, object_name: str, *, ttl_seconds: int) -> str:
        return self._signed_url(object_name, ttl_seconds=ttl_seconds, method="GET")

    def generate_put_url(
        self,
        object_name: str,
        *,
        ttl_seconds: int,
        content_type: str,
    ) -> str:
        return self._signed_url(
            object_name,
            ttl_seconds=ttl_seconds,
            method="PUT",
            content_type=content_type,
        )

    def _signed_url(
        self,
        object_name: str,
        *,
        ttl_seconds: int,
        method: str,
        content_type: str | None = None,
    ) -> str:
        client = self._ensure_client()
        blob = client.bucket(self.bucket).blob(object_name)
        kwargs = {
            "version": "v4",
            "expiration": timedelta(seconds=ttl_seconds),
            "method": method,
        }
        if content_type:
            kwargs["content_type"] = content_type
        kwargs.update(self._signing_kwargs())

        try:
            return blob.generate_signed_url(**kwargs)
        except NotFound as e:
            raise UpstreamError(f"object not found while signing: {object_name}") from e
        except GoogleAPIError as e:
            raise UpstreamError(f"gcs signing failed for {object_name}") from e

    def _signing_kwargs(self) -> dict:
        """Compute metadata credentials (Cloud Run default) have no private
        key, so V4 signing must go through the IAM signBlob API. The library
        does this when we pass service_account_email + a fresh access_token.

        When a key-bearing service-account JSON is present (local dev), we
        return {} and the library signs locally.
        """
        creds = self._get_credentials()
        if hasattr(creds, "signer_email") and getattr(creds, "_private_key_id", None):
            return {}
        if not self._sa_email:
            raise UpstreamError(
                "SERVICE_ACCOUNT_EMAIL must be set to sign URLs without a private key"
            )
        if not creds.valid:
            creds.refresh(google.auth.transport.requests.Request())
        return {"service_account_email": self._sa_email, "access_token": creds.token}

    def _get_credentials(self):
        if self._credentials is None:
            self._credentials, _ = google.auth.default(
                scopes=["https://www.googleapis.com/auth/cloud-platform"],
            )
        return self._credentials
