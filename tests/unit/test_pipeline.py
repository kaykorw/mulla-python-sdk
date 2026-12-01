from __future__ import annotations

import logging
import re
from typing import Any

import pytest

from mulla import (
    APIConnectionError,
    ApiServerError,
    InvalidArgumentError,
    MullaClient,
    NotFoundError,
    RateLimitError,
    Request,
    Response,
)
from mulla._http.retry import ExponentialBackoff
from mulla.testing import FakeTransport
from tests.conftest import BASE, TEST_KEY, make_client

UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
CHARGE = {"provider": "MTN_RW", "amount": 1500, "phone_number": "+250788123456"}


def test_headers(client: MullaClient, fake: FakeTransport) -> None:
    fake.push_json({"id": "ch_1"})
    client.charges.initiate(CHARGE)
    request = fake.last_request()
    assert request.header("x-api-key") == TEST_KEY
    assert request.header("accept") == "application/json"
    assert request.header("content-type") == "application/json"
    assert re.match(r"^mulla-python/\d+\.\d+\.\d+ Python/\d+\.\d+\.\d+$", request.header("user-agent") or "")
    assert re.match(r"^mulla-python/\d+\.\d+\.\d+$", request.header("x-platform") or "")
    assert request.header("x-device-id") == client.config.device_id
    assert UUID.match(request.header("x-idempotency-key") or "")


def test_get_has_no_body_headers_or_idempotency(client: MullaClient, fake: FakeTransport) -> None:
    fake.push_json({"id": "ch_1"})
    client.charges.retrieve("ch_1")
    request = fake.last_request()
    assert request.method == "GET"
    assert request.url == f"{BASE}/charges/ch_1"
    assert request.body is None
    assert not request.has_header("content-type")
    assert not request.has_header("x-idempotency-key")


def test_patch_has_no_idempotency_key(client: MullaClient, fake: FakeTransport) -> None:
    fake.push_json({"id": "cus_1"})
    client.customers.update("cus_1", full_name="A")
    assert not fake.last_request().has_header("x-idempotency-key")


def test_client_lang_sets_headers(fake: FakeTransport) -> None:
    client = make_client(fake, lang="fr")
    fake.push_json({"id": "ch_1"})
    client.charges.retrieve("ch_1")
    assert fake.last_request().header("x-lang") == "fr"
    assert fake.last_request().header("accept-language") == "fr"


def test_request_options(client: MullaClient, fake: FakeTransport) -> None:
    fake.push_json({"id": "ch_1"})
    key = "0b3c2a8e-1b3d-4e5f-9a7b-0c1d2e3f4a5b"
    client.charges.initiate(
        CHARGE, options={"idempotency_key": key, "lang": "rw", "timeout": 5, "headers": {"X-Trace": "t1"}}
    )
    request = fake.last_request()
    assert request.header("x-idempotency-key") == key
    assert request.header("x-lang") == "rw"
    assert request.header("x-trace") == "t1"
    assert request.timeout == 5


@pytest.mark.parametrize(
    "options",
    [{"idempotency_key": "nope"}, {"lang": "de"}, {"timeout": 0}, {"retries": 3}],
)
def test_bad_request_options(client: MullaClient, fake: FakeTransport, options: dict[str, Any]) -> None:
    with pytest.raises(InvalidArgumentError):
        client.charges.retrieve("ch_1", options=options)
    fake.assert_nothing_sent()


def test_get_retries_on_server_errors_then_succeeds(
    client: MullaClient, fake: FakeTransport, sleeps: list[float]
) -> None:
    fake.push_error(503, "UNAVAILABLE").push_error(500, "BOOM").push_json({"id": "ch_1"})
    assert client.charges.retrieve("ch_1").id == "ch_1"
    fake.assert_sent_count(3)
    assert len(sleeps) == 2


def test_retries_stop_after_max(client: MullaClient, fake: FakeTransport) -> None:
    for _ in range(3):
        fake.push_error(502, "BAD_GATEWAY")
    with pytest.raises(ApiServerError):
        client.charges.retrieve("ch_1")
    fake.assert_sent_count(3)


def test_post_is_not_retried_on_500(client: MullaClient, fake: FakeTransport) -> None:
    fake.push_error(500, "BOOM")
    with pytest.raises(ApiServerError):
        client.charges.initiate(CHARGE)
    fake.assert_sent_count(1)


def test_post_retries_on_503_with_same_idempotency_key(client: MullaClient, fake: FakeTransport) -> None:
    fake.push_error(503, "UNAVAILABLE").push_json({"id": "ch_1"})
    client.charges.initiate(CHARGE)
    keys = {r.header("x-idempotency-key") for r in fake.requests}
    assert len(fake.requests) == 2
    assert len(keys) == 1


def test_post_retries_connection_error_only_when_never_sent(client: MullaClient, fake: FakeTransport) -> None:
    fake.push_connection_error(request_may_have_been_sent=False).push_json({"id": "ch_1"})
    client.charges.initiate(CHARGE)
    fake.assert_sent_count(2)

    fake2 = FakeTransport().push_connection_error("read timeout", request_may_have_been_sent=True)
    with pytest.raises(APIConnectionError) as info:
        make_client(fake2).charges.initiate(CHARGE)
    assert info.value.request_may_have_been_sent
    fake2.assert_sent_count(1)


def test_get_retries_any_connection_error(client: MullaClient, fake: FakeTransport) -> None:
    fake.push_connection_error(request_may_have_been_sent=True).push_json({"id": "ch_1"})
    client.charges.retrieve("ch_1")
    fake.assert_sent_count(2)


def test_retry_after_is_honoured(client: MullaClient, fake: FakeTransport, sleeps: list[float]) -> None:
    fake.push_error(429, "RATE_LIMITED", headers={"Retry-After": "3"}).push_json({"id": "ch_1"})
    client.charges.retrieve("ch_1")
    assert sleeps == [3.0]


def test_long_retry_after_is_not_retried(client: MullaClient, fake: FakeTransport) -> None:
    fake.push_error(429, "RATE_LIMITED", headers={"Retry-After": "30"})
    with pytest.raises(RateLimitError) as info:
        client.charges.retrieve("ch_1")
    assert info.value.retry_after == 30
    fake.assert_sent_count(1)


def test_backoff_delays() -> None:
    backoff = ExponentialBackoff(5, jitter=False)
    assert [backoff.delay(n, None) for n in (1, 2, 3, 4, 5, 6)] == [0.5, 1.0, 2.0, 4.0, 8.0, 8.0]
    jittered = ExponentialBackoff(5)
    for _ in range(50):
        assert 0.5 <= jittered.delay(2, None) <= 1.0


def test_max_retries_zero(fake: FakeTransport) -> None:
    client = make_client(fake, max_retries=0)
    fake.push_error(503, "UNAVAILABLE")
    with pytest.raises(ApiServerError):
        client.charges.retrieve("ch_1")
    fake.assert_sent_count(1)


def test_user_middleware_function_and_object(fake: FakeTransport) -> None:
    seen: list[str] = []

    def tag(request: Request, next: Any) -> Response:
        seen.append(f"fn:{request.attributes.get('attempt')}")
        return next(request.with_header("x-tag", "1"))

    class Obj:
        def handle(self, request: Request, next: Any) -> Response:
            response: Response = next(request)
            seen.append(f"obj:{response.status_code}")
            return response

    client = make_client(fake, middleware=[tag, Obj()])
    fake.push_json({"id": "ch_1"})
    client.charges.retrieve("ch_1")
    assert seen == ["fn:1", "obj:200"]
    assert fake.last_request().header("x-tag") == "1"


def test_middleware_must_return_response(fake: FakeTransport) -> None:
    client = make_client(fake, middleware=[lambda request, next: None])
    with pytest.raises(ValueError, match="must return a Response"):
        client.charges.retrieve("ch_1")


def test_logging_callable_redacts(fake: FakeTransport) -> None:
    lines: list[tuple[str, str, dict[str, Any]]] = []
    client = make_client(fake, logger=lambda level, message, context: lines.append((level, message, context)))
    fake.push_json({"id": "cs_1"}).push_error(404, "NOT_FOUND").push_error(500, "X").push_error(
        500, "X"
    ).push_error(500, "X")
    client.checkout.retrieve("cs_1", "tok_secret")
    with pytest.raises(NotFoundError):
        client.charges.retrieve("missing")
    with pytest.raises(ApiServerError):
        client.charges.retrieve("boom")
    assert lines[0][0] == "debug"
    assert "tok_secret" not in lines[0][1]
    assert "token=***" in lines[0][1]
    assert lines[1][0] == "warning"
    assert lines[2][0] == "error"
    assert [line[2]["attempt"] for line in lines[2:]] == [1, 2, 3]
    joined = repr(lines)
    assert TEST_KEY not in joined


def test_logging_stdlib_logger(fake: FakeTransport, caplog: pytest.LogCaptureFixture) -> None:
    client = make_client(fake, logger=logging.getLogger("mulla.test"))
    fake.push_json({"id": "ch_1"})
    with caplog.at_level(logging.DEBUG, logger="mulla.test"):
        client.charges.retrieve("ch_1")
    assert "Mulla GET" in caplog.text
    assert TEST_KEY not in caplog.text


def test_broken_logger_never_breaks_requests(fake: FakeTransport) -> None:
    def boom(level: str, message: str, context: dict[str, Any]) -> None:
        raise RuntimeError("logger down")

    client = make_client(fake, logger=boom)
    fake.push_json({"id": "ch_1"})
    assert client.charges.retrieve("ch_1").id == "ch_1"


def test_header_injection_is_rejected(client: MullaClient, fake: FakeTransport) -> None:
    with pytest.raises(ValueError, match="line break"):
        client.charges.retrieve("ch_1", options={"headers": {"x-evil": "a\r\nx-api-key: stolen"}})
    with pytest.raises(ValueError, match="header name"):
        client.charges.retrieve("ch_1", options={"headers": {"bad name": "x"}})
    fake.assert_nothing_sent()


def test_request_repr_masks_key(client: MullaClient, fake: FakeTransport) -> None:
    fake.push_json({"id": "ch_1"})
    client.charges.retrieve("ch_1")
    assert TEST_KEY not in repr(fake.last_request())


def test_invalid_json_response(client: MullaClient, fake: FakeTransport) -> None:
    fake.push(Response(200, {"content-type": "text/html"}, b"<html>"))
    with pytest.raises(Exception, match="not valid JSON"):
        client.charges.retrieve("ch_1")


def test_empty_queue_message(client: MullaClient) -> None:
    with pytest.raises(AssertionError, match="no queued response for GET"):
        client.charges.retrieve("ch_1")


def test_default_transport_is_httpx() -> None:
    from mulla import HttpxTransport

    client = MullaClient(TEST_KEY)
    assert isinstance(client._requestor.transport, HttpxTransport)
    client.close()
