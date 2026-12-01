"""Framework-independent webhook endpoint core: verify, skip duplicates, run listeners, pick the status.

Wrap it in a few lines for any framework (see the README for Flask, Django and FastAPI)::

    processor = WebhookProcessor(secret, on={"charge.success": handle_paid})
    result = processor.process(request.get_data(), request.headers)
    return result.body, result.status
"""

from __future__ import annotations

import inspect
import logging
from collections.abc import Awaitable, Mapping
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Union

from ..enums import WebhookEventType
from ..errors import SignatureVerificationError
from .dispatcher import EventDispatcher, Listener
from .event import Event
from .webhook import HeadersLike, Payload, Webhook

_log = logging.getLogger("mulla.webhooks")

DuplicateCheck = Callable[[Event], Union[bool, Awaitable[bool]]]
ErrorHandler = Callable[[BaseException, Event], None]


@dataclass(frozen=True)
class WebhookResult:
    """``status`` is 200 (handled or duplicate), 400 (bad signature) or 500 (a listener failed: Mulla retries)."""

    status: int
    body: dict[str, Any] = field(default_factory=dict)
    event: Optional[Event] = None


def _default_on_error(error: BaseException, event: Event) -> None:
    _log.error("Mulla webhook listener failed for %s %s", event.type, event.id, exc_info=error)


class WebhookProcessor:
    def __init__(
        self,
        secret: str,
        *,
        on: Mapping[WebhookEventType | str, Listener] | None = None,
        on_any: Listener | None = None,
        dispatcher: EventDispatcher | None = None,
        is_duplicate: DuplicateCheck | None = None,
        on_error: ErrorHandler | None = None,
        tolerance_seconds: int = 300,
    ) -> None:
        self._webhook = Webhook(secret, tolerance_seconds)
        self._dispatcher = dispatcher or EventDispatcher()
        for event_type, listener in (on or {}).items():
            self._dispatcher.on(event_type, listener)
        if on_any is not None:
            self._dispatcher.on_any(on_any)
        self._is_duplicate = is_duplicate
        self._on_error = on_error or _default_on_error

    @property
    def dispatcher(self) -> EventDispatcher:
        return self._dispatcher

    def _verify(self, payload: Payload, headers: HeadersLike) -> Event | WebhookResult:
        try:
            return self._webhook.construct_event(payload, headers)
        except SignatureVerificationError as error:
            return WebhookResult(400, {"received": False, "error": error.message})

    def process(self, payload: Payload, headers: HeadersLike) -> WebhookResult:
        verified = self._verify(payload, headers)
        if isinstance(verified, WebhookResult):
            return verified
        event = verified
        try:
            if self._is_duplicate is not None:
                duplicate = self._is_duplicate(event)
                if inspect.isawaitable(duplicate):
                    raise TypeError("is_duplicate is async: use process_async().")
                if duplicate:
                    return WebhookResult(200, {"received": True, "duplicate": True}, event)
            self._dispatcher.dispatch(event)
        except Exception as error:
            self._on_error(error, event)
            return WebhookResult(500, {"received": False, "error": "Webhook handler failed"}, event)
        return WebhookResult(200, {"received": True}, event)

    async def process_async(self, payload: Payload, headers: HeadersLike) -> WebhookResult:
        verified = self._verify(payload, headers)
        if isinstance(verified, WebhookResult):
            return verified
        event = verified
        try:
            if self._is_duplicate is not None:
                duplicate = self._is_duplicate(event)
                if inspect.isawaitable(duplicate):
                    duplicate = await duplicate
                if duplicate:
                    return WebhookResult(200, {"received": True, "duplicate": True}, event)
            await self._dispatcher.dispatch_async(event)
        except Exception as error:
            self._on_error(error, event)
            return WebhookResult(500, {"received": False, "error": "Webhook handler failed"}, event)
        return WebhookResult(200, {"received": True}, event)
