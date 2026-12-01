from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Union

from ..errors import InvalidArgumentError, SignatureVerificationError
from .event import Event
from .verifiers import SignatureVerifier, V1SignatureVerifier, V2SignatureVerifier

HeadersLike = Union[Mapping[str, Any], Iterable[tuple[str, str]], str, None]
Payload = Union[bytes, bytearray, memoryview, str]


def normalize_headers(headers: HeadersLike) -> dict[str, str]:
    """Lower-cases header names; accepts dicts, Werkzeug/Starlette/Django header objects, or pairs.

    A bare string is treated as the ``x-webhook-signature`` value.
    """
    if headers is None:
        return {}
    if isinstance(headers, str):
        return {V1SignatureVerifier.HEADER: headers}
    items: Iterable[tuple[Any, Any]] = headers.items() if isinstance(headers, Mapping) else headers
    out: dict[str, str] = {}
    for name, value in items:
        key = str(name).lower().replace("_", "-")
        if key.startswith("http-"):  # Django request.META style (HTTP_X_WEBHOOK_SIGNATURE)
            key = key[5:]
        if isinstance(value, (list, tuple)):
            value = value[0] if value else ""
        if isinstance(value, bytes):
            value = value.decode("latin-1")
        out.setdefault(key, str(value))
    return out


def _raw(payload: Payload) -> bytes:
    if isinstance(payload, str):
        return payload.encode("utf-8")
    if isinstance(payload, (bytes, bytearray, memoryview)):
        return bytes(payload)
    raise InvalidArgumentError(
        "Pass the raw request body (bytes or str) to verify a webhook, not parsed JSON: "
        "re-encoding changes the bytes and breaks the signature."
    )


class Webhook:
    """Verifies webhook signatures and parses events.

    ::

        event = client.webhooks().construct_event(request.body, request.headers)
    """

    def __init__(
        self,
        secret: str,
        tolerance_seconds: int = 300,
        verifiers: Sequence[SignatureVerifier] | None = None,
    ) -> None:
        if not isinstance(secret, str) or secret == "":
            raise InvalidArgumentError(
                "Webhook secret is empty. Use the secret shown when you created or rotated your webhook endpoint."
            )
        self._secret = secret
        self._verifiers: tuple[SignatureVerifier, ...] = tuple(
            verifiers
            if verifiers is not None
            else (V2SignatureVerifier(tolerance_seconds), V1SignatureVerifier())
        )

    def __repr__(self) -> str:
        return "Webhook(secret='****')"

    def construct_event(self, payload: Payload, headers: HeadersLike) -> Event:
        """Verifies the signature and returns the :class:`Event`.

        Raises :class:`~mulla.errors.SignatureVerificationError` (answer HTTP 400) when invalid.
        """
        raw = _raw(payload)
        normalised = normalize_headers(headers)
        self.verify(raw, normalised)
        try:
            decoded = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            decoded = None
        if not isinstance(decoded, dict) or "event" not in decoded:
            raise SignatureVerificationError("Webhook body is not a valid Mulla event.")
        return Event.from_payload(decoded)

    parse = construct_event

    def verify(self, payload: Payload, headers: HeadersLike) -> None:
        raw = _raw(payload)
        normalised = headers if isinstance(headers, dict) else normalize_headers(headers)
        for verifier in self._verifiers:
            if verifier.supports(normalised):
                verifier.verify(raw, normalised, self._secret)
                return
        raise SignatureVerificationError(
            'No Mulla signature header found (expected "x-webhook-signature"). Is this request really from Mulla?'
        )

    @classmethod
    def construct(
        cls, payload: Payload, headers: HeadersLike, secret: str, tolerance_seconds: int = 300
    ) -> Event:
        """One-shot form: ``Webhook.construct(body, headers, secret)``."""
        return cls(secret, tolerance_seconds).construct_event(payload, headers)


def construct_event(
    payload: Payload, headers: HeadersLike, secret: str, tolerance_seconds: int = 300
) -> Event:
    """``mulla.webhooks.construct_event(body, headers, secret)``: verify and parse in one call."""
    return Webhook(secret, tolerance_seconds).construct_event(payload, headers)
