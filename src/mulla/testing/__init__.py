"""Test helpers: a fake transport (no network) and a webhook signer.

::

    from mulla import MullaClient
    from mulla.testing import FakeTransport

    fake = FakeTransport().push_json({"id": "ch_1", "status": "PENDING"})
    client = MullaClient("sk_test_abc_123", transport=fake, sleep=lambda s: None)
    client.charges.initiate(provider="MTN_RW", amount=100, phone_number="0788123456")
    fake.assert_sent(lambda r: r.method == "POST" and r.url.endswith("/charges/initiate"))

The same ``FakeTransport`` works with ``AsyncMullaClient``.
"""

from __future__ import annotations

import json
import time
from collections import deque
from collections.abc import Mapping
from typing import Any, Callable, Union

from .._http.request import Request
from .._http.response import Response
from .._support.uuid import uuid_v4
from ..errors import APIConnectionError
from ..webhooks.verifiers import V1SignatureVerifier, V2SignatureVerifier

Queued = Union[Response, BaseException, Callable[[Request], Response]]

__all__ = ["FakeTransport", "SignedWebhook", "WebhookSigner"]


class FakeTransport:
    """Records every request and answers from a queue of canned responses."""

    def __init__(self) -> None:
        self._queue: deque[Queued] = deque()
        self._requests: list[Request] = []

    def push(self, response: Queued) -> FakeTransport:
        """Queues a ``Response``, an exception to raise, or a callable ``(request) -> Response``."""
        self._queue.append(response)
        return self

    def push_json(
        self, body: Any, status: int = 200, headers: Mapping[str, str] | None = None
    ) -> FakeTransport:
        return self.push(Response.from_json(body, status, headers))

    def push_error(
        self,
        status: int,
        error_code: str,
        message: str = "Error",
        extra: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> FakeTransport:
        """Queues an error in the API's shape: ``{statusCode, message, errorCode, ...extra}``."""
        body = {"statusCode": status, "message": message, "errorCode": error_code, **(extra or {})}
        return self.push_json(body, status, headers)

    def push_connection_error(
        self, message: str = "Connection refused", *, request_may_have_been_sent: bool = False
    ) -> FakeTransport:
        return self.push(APIConnectionError(message, request_may_have_been_sent=request_may_have_been_sent))

    def send(self, request: Request) -> Response:
        self._requests.append(request)
        if not self._queue:
            raise AssertionError(
                f"FakeTransport has no queued response for {request.method} {request.url}. "
                "Queue one with push_json(), push_error() or push()."
            )
        item = self._queue.popleft()
        if isinstance(item, BaseException):
            raise item
        if isinstance(item, Response):
            return item
        return item(request)

    @property
    def requests(self) -> list[Request]:
        return list(self._requests)

    def last_request(self) -> Request:
        if not self._requests:
            raise AssertionError("FakeTransport has not sent any request.")
        return self._requests[-1]

    def last_body(self) -> Any:
        """The decoded JSON body of the last request."""
        return self.last_request().json()

    def assert_sent(self, matcher: Callable[[Request], bool]) -> None:
        if not any(matcher(request) for request in self._requests):
            sent = ", ".join(f"{r.method} {r.url}" for r in self._requests) or "nothing"
            raise AssertionError(f"No request matched. Sent: {sent}.")

    def assert_sent_count(self, count: int) -> None:
        if len(self._requests) != count:
            raise AssertionError(f"Expected {count} request(s), sent {len(self._requests)}.")

    def assert_nothing_sent(self) -> None:
        self.assert_sent_count(0)


class SignedWebhook(dict):  # type: ignore[type-arg]
    """``{"body": str, "headers": dict}``, also usable as ``signed.body`` / ``signed.headers``."""

    @property
    def body(self) -> str:
        return str(self["body"])

    @property
    def headers(self) -> dict[str, str]:
        return dict(self["headers"])


class WebhookSigner:
    """Builds correctly signed webhook deliveries for your endpoint's tests."""

    @staticmethod
    def event(
        event_type: str,
        data: Mapping[str, Any],
        secret: str,
        *,
        event_id: str | None = None,
        timestamp: int | None = None,
    ) -> SignedWebhook:
        body = json.dumps(
            {"event": event_type, "event_id": event_id or uuid_v4(), "data": dict(data)},
            separators=(",", ":"),
        )
        return SignedWebhook(body=body, headers=WebhookSigner.headers(body, secret, timestamp))

    @staticmethod
    def headers(body: str | bytes, secret: str, timestamp: int | None = None) -> dict[str, str]:
        """v1 and v2 signature headers for ``body``."""
        raw = body.encode("utf-8") if isinstance(body, str) else body
        ts = int(time.time()) if timestamp is None else timestamp
        return {
            "content-type": "application/json",
            V1SignatureVerifier.HEADER: V1SignatureVerifier.sign(raw, secret),
            V2SignatureVerifier.TIMESTAMP_HEADER: str(ts),
            V2SignatureVerifier.SIGNATURE_HEADER: V2SignatureVerifier.sign(raw, secret, ts),
        }

    @staticmethod
    def v1_headers(body: str | bytes, secret: str) -> dict[str, str]:
        """Only the v1 header: what Mulla's servers send today."""
        raw = body.encode("utf-8") if isinstance(body, str) else body
        return {
            "content-type": "application/json",
            V1SignatureVerifier.HEADER: V1SignatureVerifier.sign(raw, secret),
        }
