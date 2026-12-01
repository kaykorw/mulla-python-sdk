"""Strategy: one verifier per signature scheme. The first verifier whose headers are present decides."""

from __future__ import annotations

import hashlib
import hmac
import time
from collections.abc import Mapping
from typing import Callable, Protocol, runtime_checkable

from ..errors import SignatureVerificationError

_MISMATCH = (
    "Webhook signature does not match. Make sure you pass the raw request body "
    "(not re-encoded JSON) and the secret of your current webhook endpoint."
)


@runtime_checkable
class SignatureVerifier(Protocol):
    def supports(self, headers: Mapping[str, str]) -> bool: ...

    def verify(self, payload: bytes, headers: Mapping[str, str], secret: str) -> None: ...


def _hmac(secret: str, message: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha512).hexdigest()


class V1SignatureVerifier:
    """``x-webhook-signature``: hex HMAC-SHA512 of the raw body. What Mulla sends today."""

    HEADER = "x-webhook-signature"

    @staticmethod
    def sign(payload: bytes, secret: str) -> str:
        return _hmac(secret, payload)

    def supports(self, headers: Mapping[str, str]) -> bool:
        return self.HEADER in headers

    def verify(self, payload: bytes, headers: Mapping[str, str], secret: str) -> None:
        given = headers.get(self.HEADER, "").strip().lower()
        if not given or not hmac.compare_digest(self.sign(payload, secret), given):
            raise SignatureVerificationError(_MISMATCH)


class V2SignatureVerifier:
    """``x-webhook-timestamp`` + ``x-webhook-signature-v2``: HMAC-SHA512 of ``"{timestamp}.{body}"``.

    Rejects deliveries older or newer than ``tolerance_seconds`` (replay protection; 0 disables).
    """

    SIGNATURE_HEADER = "x-webhook-signature-v2"
    TIMESTAMP_HEADER = "x-webhook-timestamp"

    def __init__(self, tolerance_seconds: int = 300, clock: Callable[[], float] | None = None) -> None:
        self.tolerance_seconds = tolerance_seconds
        self._clock = clock or time.time

    @staticmethod
    def sign(payload: bytes, secret: str, timestamp: int) -> str:
        return _hmac(secret, str(timestamp).encode("ascii") + b"." + payload)

    def supports(self, headers: Mapping[str, str]) -> bool:
        return self.SIGNATURE_HEADER in headers

    def verify(self, payload: bytes, headers: Mapping[str, str], secret: str) -> None:
        timestamp = headers.get(self.TIMESTAMP_HEADER, "").strip()
        if not timestamp.isdigit() or not timestamp.isascii():
            raise SignatureVerificationError("Webhook timestamp header is missing or invalid.")
        if self.tolerance_seconds > 0 and abs(self._clock() - int(timestamp)) > self.tolerance_seconds:
            raise SignatureVerificationError(
                f"Webhook timestamp is outside the {self.tolerance_seconds} second tolerance "
                "(possible replay, or the server clock is wrong)."
            )
        given = headers.get(self.SIGNATURE_HEADER, "").strip().lower()
        if not given or not hmac.compare_digest(self.sign(payload, secret, int(timestamp)), given):
            raise SignatureVerificationError(_MISMATCH)
