"""Observer: register listeners per event type, then dispatch verified events to them."""

from __future__ import annotations

import inspect
from typing import Any, Callable

from ..enums import WebhookEventType
from .event import Event

Listener = Callable[[Event], Any]
_ANY = "*"


class EventDispatcher:
    """::

    dispatcher = EventDispatcher()
    dispatcher.on("charge.success", lambda event: mark_paid(event.object_id()))
    dispatcher.on_any(log_event)
    dispatcher.dispatch(event)          # sync listeners
    await dispatcher.dispatch_async(event)  # sync or async listeners
    """

    def __init__(self) -> None:
        self._listeners: dict[str, list[Listener]] = {}

    def on(self, event_type: WebhookEventType | str, listener: Listener | None = None) -> Any:
        """Adds a listener. Also usable as a decorator: ``@dispatcher.on("charge.success")``."""
        key = event_type.value if isinstance(event_type, WebhookEventType) else str(event_type)

        def register(fn: Listener) -> Listener:
            self._listeners.setdefault(key, []).append(fn)
            return fn

        return register(listener) if listener is not None else register

    def on_any(self, listener: Listener | None = None) -> Any:
        return self.on(_ANY, listener)

    def has_listeners(self, event_type: WebhookEventType | str) -> bool:
        key = event_type.value if isinstance(event_type, WebhookEventType) else str(event_type)
        return bool(self._listeners.get(key)) or bool(self._listeners.get(_ANY))

    def _for(self, event: Event) -> list[Listener]:
        return [*self._listeners.get(event.type, []), *self._listeners.get(_ANY, [])]

    def dispatch(self, event: Event) -> int:
        """Calls the type's listeners, then the catch-all ones. Returns how many ran."""
        listeners = self._for(event)
        for listener in listeners:
            result = listener(event)
            if inspect.isawaitable(result):
                close = getattr(result, "close", None)
                if callable(close):
                    close()
                raise TypeError(
                    "An async webhook listener was dispatched synchronously. Use dispatch_async() "
                    "or WebhookProcessor.process_async()."
                )
        return len(listeners)

    async def dispatch_async(self, event: Event) -> int:
        listeners = self._for(event)
        for listener in listeners:
            result = listener(event)
            if inspect.isawaitable(result):
                await result
        return len(listeners)
