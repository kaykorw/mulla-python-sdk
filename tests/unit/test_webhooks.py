from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest

from mulla import (
    Event,
    EventDispatcher,
    InvalidArgumentError,
    MullaClient,
    SignatureVerificationError,
    Webhook,
    WebhookEventType,
    WebhookProcessor,
    construct_event,
)
from mulla.testing import WebhookSigner
from mulla.webhooks import V1SignatureVerifier, V2SignatureVerifier, normalize_headers

VECTOR = json.loads(
    (Path(__file__).parent.parent / "fixtures" / "webhooks" / "charge_success.json").read_text()
)
SECRET = "whsec_test_secret"


def test_shared_vector_v1() -> None:
    assert V1SignatureVerifier.sign(VECTOR["body"].encode(), VECTOR["secret"]) == VECTOR["v1_signature"]
    event = construct_event(VECTOR["body"], {"X-Webhook-Signature": VECTOR["v1_signature"]}, VECTOR["secret"])
    assert event.type == "charge.success"
    assert event.event_type is WebhookEventType.CHARGE_SUCCESS


def test_shared_vector_v2() -> None:
    assert (
        V2SignatureVerifier.sign(VECTOR["body"].encode(), VECTOR["secret"], VECTOR["timestamp"])
        == VECTOR["v2_signature"]
    )
    headers = {
        "x-webhook-timestamp": str(VECTOR["timestamp"]),
        "x-webhook-signature-v2": VECTOR["v2_signature"],
    }
    event = Webhook(VECTOR["secret"], tolerance_seconds=0).construct_event(VECTOR["body"].encode(), headers)
    assert event.object_id() is not None


def test_signed_event_round_trip() -> None:
    signed = WebhookSigner.event(
        "payout.success", {"payout": {"id": "po_1"}, "amount": "500"}, SECRET, event_id="evt_1"
    )
    event = construct_event(signed.body, signed.headers, SECRET)
    assert event.id == "evt_1"
    assert event.is_payout()
    assert event.object_id() == "po_1"
    assert event.amount() == 500
    assert event.to_dict()["event"] == "payout.success"


def test_v1_only_headers_and_bare_signature_string() -> None:
    body = json.dumps({"event": "webhook.test", "event_id": "e", "data": {}})
    headers = WebhookSigner.v1_headers(body, SECRET)
    assert construct_event(body, headers, SECRET).is_test()
    assert construct_event(body, headers["x-webhook-signature"], SECRET).is_test()


def test_bad_signature() -> None:
    signed = WebhookSigner.event("charge.success", {"charge": "ch_1"}, SECRET)
    with pytest.raises(SignatureVerificationError, match="raw request body"):
        construct_event(signed.body, signed.headers, "whsec_other")


def test_tampered_body_fails() -> None:
    signed = WebhookSigner.event("charge.success", {"amount": 100}, SECRET)
    with pytest.raises(SignatureVerificationError):
        construct_event(signed.body.replace("100", "999"), signed.headers, SECRET)


def test_v2_wins_over_v1() -> None:
    signed = WebhookSigner.event("charge.success", {}, SECRET)
    headers = {**signed.headers, "x-webhook-signature-v2": "0" * 128}
    with pytest.raises(SignatureVerificationError):
        construct_event(signed.body, headers, SECRET)


def test_v2_timestamp_tolerance() -> None:
    old = int(time.time()) - 3600
    signed = WebhookSigner.event("charge.success", {}, SECRET, timestamp=old)
    v2 = {k: v for k, v in signed.headers.items() if k != "x-webhook-signature"}
    with pytest.raises(SignatureVerificationError, match="tolerance"):
        construct_event(signed.body, v2, SECRET)
    assert Webhook(SECRET, tolerance_seconds=0).construct_event(signed.body, v2).type == "charge.success"
    with pytest.raises(SignatureVerificationError, match="timestamp"):
        construct_event(signed.body, {**v2, "x-webhook-timestamp": "abc"}, SECRET)


def test_missing_header() -> None:
    with pytest.raises(SignatureVerificationError, match="No Mulla signature header"):
        construct_event("{}", {}, SECRET)


def test_invalid_event_body() -> None:
    body = '{"not_event": 1}'
    with pytest.raises(SignatureVerificationError, match="not a valid Mulla event"):
        construct_event(body, WebhookSigner.v1_headers(body, SECRET), SECRET)


def test_parsed_json_is_rejected() -> None:
    with pytest.raises(InvalidArgumentError, match="raw request body"):
        construct_event({"event": "x"}, {}, SECRET)  # type: ignore[arg-type]


def test_empty_secret() -> None:
    with pytest.raises(InvalidArgumentError):
        Webhook("")


def test_header_shapes() -> None:
    assert normalize_headers([("X-Webhook-Signature", "abc")]) == {"x-webhook-signature": "abc"}
    assert normalize_headers({"HTTP_X_WEBHOOK_SIGNATURE": "abc"}) == {"x-webhook-signature": "abc"}
    assert normalize_headers({"x-webhook-signature": ["abc", "def"]}) == {"x-webhook-signature": "abc"}


def test_client_webhooks_uses_option_secret() -> None:
    client = MullaClient("sk_test_abc_123", webhook_secret=SECRET)
    signed = WebhookSigner.event("charge.success", {}, SECRET)
    assert client.webhooks().construct_event(signed.body, signed.headers).type == "charge.success"
    with pytest.raises(InvalidArgumentError, match="No webhook secret"):
        MullaClient("sk_test_abc_123").webhooks()
    assert SECRET not in repr(client.webhooks())


def test_event_helpers() -> None:
    event = Event.from_payload(
        {
            "event": "charge.success",
            "event_id": 7,
            "data": {
                "charge": "ch_1",
                "reference": "R",
                "transaction_id": 9,
                "status": "SUCCESSFUL",
                "currency": "RWF",
                "metadata": {"o": 1},
            },
        }
    )
    assert event.id == "7"
    assert event.is_type("charge.success")
    assert event.is_type(WebhookEventType.CHARGE_SUCCESS)
    assert event.is_charge()
    assert not event.is_invoice()
    assert (event.reference(), event.transaction_id(), event.status(), event.currency()) == (
        "R",
        "9",
        "SUCCESSFUL",
        "RWF",
    )
    assert event.metadata() == {"o": 1}
    assert event.amount() is None
    assert Event.from_payload({"event": "future.thing"}).event_type is None


def test_dispatcher() -> None:
    calls: list[str] = []
    dispatcher = EventDispatcher()
    dispatcher.on("charge.success", lambda e: calls.append("typed"))

    @dispatcher.on_any()
    def any_listener(event: Event) -> None:
        calls.append("any")

    assert dispatcher.has_listeners(WebhookEventType.CHARGE_SUCCESS)
    assert dispatcher.dispatch(Event("1", "charge.success")) == 2
    assert dispatcher.dispatch(Event("2", "payout.failed")) == 1
    assert calls == ["typed", "any", "any"]


def test_dispatcher_rejects_async_listener_in_sync_mode() -> None:
    dispatcher = EventDispatcher()

    async def listener(event: Event) -> None:
        return None

    dispatcher.on("x", listener)
    with pytest.raises(TypeError, match="dispatch_async"):
        dispatcher.dispatch(Event("1", "x"))


def test_processor_statuses() -> None:
    seen: list[str] = []
    processed: set[str] = set()

    def on_success(event: Event) -> None:
        seen.append(event.id)
        processed.add(event.id)

    def boom(event: Event) -> None:
        raise RuntimeError("db down")

    errors: list[BaseException] = []
    processor = WebhookProcessor(
        SECRET,
        on={"charge.success": on_success, WebhookEventType.CHARGE_FAILED: boom},
        is_duplicate=lambda e: e.id in processed,
        on_error=lambda error, event: errors.append(error),
    )
    ok = WebhookSigner.event("charge.success", {}, SECRET, event_id="e1")
    assert processor.process(ok.body, ok.headers).status == 200
    duplicate = processor.process(ok.body, ok.headers)
    assert duplicate.status == 200
    assert duplicate.body == {"received": True, "duplicate": True}
    assert seen == ["e1"]

    bad = processor.process(ok.body, {"x-webhook-signature": "00"})
    assert bad.status == 400
    assert bad.body["received"] is False

    failing = WebhookSigner.event("charge.failed", {}, SECRET)
    result = processor.process(failing.body, failing.headers)
    assert result.status == 500
    assert result.body == {"received": False, "error": "Webhook handler failed"}
    assert isinstance(errors[0], RuntimeError)


async def test_processor_async() -> None:
    seen: list[str] = []

    async def listener(event: Event) -> None:
        seen.append(event.type)

    async def is_duplicate(event: Event) -> bool:
        return False

    processor = WebhookProcessor(SECRET, on_any=listener, is_duplicate=is_duplicate)
    signed = WebhookSigner.event("invoice.paid", {"invoice": {"id": "inv_1"}}, SECRET)
    result = await processor.process_async(signed.body.encode(), signed.headers)
    assert result.status == 200
    assert result.event is not None
    assert result.event.object_id() == "inv_1"
    assert seen == ["invoice.paid"]


def test_signed_webhook_is_a_dict() -> None:
    signed: Any = WebhookSigner.event("charge.success", {}, SECRET)
    assert set(signed) == {"body", "headers"}
    assert signed["headers"]["content-type"] == "application/json"
