from typing import Protocol


class FaceSwapper(Protocol):
    """Contract with whatever performs the actual face-swap merge.

    The adapter is told exactly which bucket and which object names to read
    from and write to. The backend owns the naming; the swapper is a worker.
    """

    def merge(
        self,
        *,
        bucket: str,
        template_object: str,
        selfie_object: str,
        output_object: str,
    ) -> None: ...
