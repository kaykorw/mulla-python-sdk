from __future__ import annotations

import httpx
import pytest

from mulla import (
    APIConnectionError,
    AsyncHttpxTransport,
    AsyncMullaClient,
    HttpxTransport,
    MullaClient,
    Request,
)
from tests.conftest import TEST_KEY


def _client(handler: httpx.MockTransport) -> HttpxTransport:
    return HttpxTransport(client=httpx.Client(transport=handler))


def test_maps_response_and_sends_body() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(201, json={"ok": True}, headers={"X-Thing": "1"})

    transport = _client(httpx.MockTransport(handler))
    response = transport.send(
        Request("POST", "https://api.example/v1/x", {"x-a": "b"}, b'{"a":1}', timeout=3)
    )
    assert response.status_code == 201
    assert response.json() == {"ok": True}
    assert response.header("x-thing") == "1"
    assert seen[0].content == b'{"a":1}'
    assert seen[0].headers["x-a"] == "b"
    assert seen[0].extensions["timeout"]["read"] == 3
    assert seen[0].extensions["timeout"]["connect"] == 10.0


def test_redirects_are_not_followed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "https://evil.example/"})

    response = _client(httpx.MockTransport(handler)).send(Request("GET", "https://api.example/v1/x"))
    assert response.status_code == 302


@pytest.mark.parametrize(
    ("error", "may_have_been_sent"),
    [
        (httpx.ConnectError("refused"), False),
        (httpx.ConnectTimeout("slow dns"), False),
        (httpx.ReadTimeout("slow"), True),
        (httpx.RemoteProtocolError("dropped"), True),
        (httpx.WriteError("broken pipe"), True),
    ],
)
def test_connection_error_classification(error: Exception, may_have_been_sent: bool) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    with pytest.raises(APIConnectionError) as info:
        _client(httpx.MockTransport(handler)).send(Request("POST", "https://api.example/v1/x", body=b"{}"))
    assert info.value.request_may_have_been_sent is may_have_been_sent
    assert "Could not reach Mulla" in str(info.value)


def test_real_connection_refused_is_never_sent() -> None:
    client = MullaClient(TEST_KEY, base_url="http://127.0.0.1:9", max_retries=0, connect_timeout=2)
    with pytest.raises(APIConnectionError) as info:
        client.charges.initiate(provider="MTN_RW", amount=1, phone_number="+250788123456")
    assert info.value.request_may_have_been_sent is False
    client.close()


async def test_async_transport() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": "ch_1", "status": "PENDING"})

    transport = AsyncHttpxTransport(client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    client = AsyncMullaClient(TEST_KEY, transport=transport)
    charge = await client.charges.retrieve("ch_1")
    assert charge.id == "ch_1"
    await client.aclose()


async def test_async_connection_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    transport = AsyncHttpxTransport(client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    with pytest.raises(APIConnectionError) as info:
        await transport.send(Request("GET", "https://api.example/v1/x"))
    assert info.value.request_may_have_been_sent is False


def test_close_without_use_is_safe() -> None:
    transport = HttpxTransport()
    transport.close()
    transport.close()
