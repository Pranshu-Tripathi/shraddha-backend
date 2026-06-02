import logging

import google.auth.transport.requests
import google.oauth2.id_token
import httpx

from app.adapters.face_swap.base import FaceSwapper
from app.core.errors import UpstreamError

logger = logging.getLogger(__name__)


class HTTPFaceSwapper(FaceSwapper):
    """Calls a separately-deployed face-swap Cloud Run service over HTTPS.

    Auth: a Google-signed ID token whose audience is the target service URL.
    On Cloud Run this works out-of-the-box via metadata server. Locally it
    requires `gcloud auth application-default login` plus the user holding
    `roles/run.invoker` on the target.

    The contract assumed for the face-swap service:
        POST {service_url}/merge
        body: {bucket, template_object, selfie_object, output_object}
        success: 200, response body is opaque (we only care about the side effect).

    If the actual service uses a different shape, this is the only file to
    update — services and routers don't change.
    """

    _MERGE_PATH = "/merge"

    def __init__(self, service_url: str, *, timeout_seconds: float = 60.0) -> None:
        self._service_url = service_url.rstrip("/")
        self._timeout = timeout_seconds
        self._client = httpx.Client(timeout=httpx.Timeout(timeout_seconds))

    def merge(
        self,
        *,
        bucket: str,
        template_object: str,
        selfie_object: str,
        output_object: str,
    ) -> None:
        token = self._fetch_id_token()
        try:
            response = self._client.post(
                f"{self._service_url}{self._MERGE_PATH}",
                json={
                    "bucket": bucket,
                    "template_object": template_object,
                    "selfie_object": selfie_object,
                    "output_object": output_object,
                },
                headers={"Authorization": f"Bearer {token}"},
            )
        except httpx.HTTPError as e:
            raise UpstreamError("face-swap service unreachable") from e

        if response.status_code >= 400:
            logger.error(
                "face_swap_failed",
                extra={"status": response.status_code, "body": response.text[:500]},
            )
            raise UpstreamError(f"face-swap service returned {response.status_code}")

    def _fetch_id_token(self) -> str:
        try:
            return google.oauth2.id_token.fetch_id_token(
                google.auth.transport.requests.Request(),
                self._service_url,
            )
        except Exception as e:  # noqa: BLE001 — google libs raise broadly
            raise UpstreamError("could not mint identity token for face-swap call") from e
