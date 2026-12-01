from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Union

from ..enums import WebhookEventType

Number = Union[int, float]


def _scalar(value: Any) -> str | None:
    if value is None or isinstance(value, (dict, list)):
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


@dataclass(frozen=True)
class Event:
    """A verified webhook event.

    - ``type``: ``"charge.success"``; ``event_type``: the enum (``None`` for unknown future events).
    - ``id``: unique event id. Store it to ignore duplicate deliveries.
    - ``data``: the raw payload data; ``object_id()`` is the charge / payout / invoice concerned.
    """

    id: str
    type: str
    data: dict[str, Any] = field(default_factory=dict)

    @property
    def event_type(self) -> WebhookEventType | None:
        return WebhookEventType.try_from(self.type)

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> Event:
        data = payload.get("data")
        return cls(
            id=_scalar(payload.get("event_id")) or "",
            type=_scalar(payload.get("event")) or "",
            data=dict(data) if isinstance(data, Mapping) else {},
        )

    def is_type(self, event_type: WebhookEventType | str) -> bool:
        return self.type == (event_type.value if isinstance(event_type, WebhookEventType) else event_type)

    def is_test(self) -> bool:
        return self.event_type is WebhookEventType.WEBHOOK_TEST

    def is_charge(self) -> bool:
        return self.type.startswith("charge.")

    def is_payout(self) -> bool:
        return self.type.startswith("payout.")

    def is_invoice(self) -> bool:
        return self.type.startswith("invoice.")

    def object_id(self) -> str | None:
        """Id of the charge, payout or invoice the event is about."""
        for key in ("charge", "payout", "invoice"):
            value = self.data.get(key)
            if isinstance(value, Mapping):
                inner = _scalar(value.get("id"))
                if inner is not None:
                    return inner
            elif value is not None:
                scalar = _scalar(value)
                if scalar is not None:
                    return scalar
        return None

    def reference(self) -> str | None:
        return _scalar(self.data.get("reference"))

    def transaction_id(self) -> str | None:
        return _scalar(self.data.get("transaction_id"))

    def status(self) -> str | None:
        return _scalar(self.data.get("status"))

    def currency(self) -> str | None:
        return _scalar(self.data.get("currency"))

    def amount(self) -> Number | None:
        value = self.data.get("amount")
        if isinstance(value, bool) or value is None:
            return None
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        return int(number) if number.is_integer() else number

    def metadata(self) -> dict[str, Any] | None:
        """Your metadata from the original charge/payout, when the server includes it."""
        value = self.data.get("metadata")
        return dict(value) if isinstance(value, Mapping) else None

    def to_dict(self) -> dict[str, Any]:
        return {"event": self.type, "event_id": self.id, "data": self.data}
