from __future__ import annotations

from typing import Any

import pytest

from mulla import (
    AsyncCollection,
    AsyncMullaClient,
    Charge,
    InvalidArgumentError,
    NotFoundError,
    Request,
    Response,
)
from mulla.testing import FakeTransport
from tests.conftest import BASE, TEST_KEY, make_async_client


async def test_initiate_and_headers(aclient: AsyncMullaClient, fake: FakeTransport) -> None:
    fake.push_json({"id": "ch_1", "status": "PENDING"})
    charge = await aclient.charges.initiate(provider="MTN_RW", amount=1500, phone_number="0788123456")
    assert isinstance(charge, Charge)
    request = fake.last_request()
    assert request.url == f"{BASE}/charges/initiate"
    assert request.header("x-api-key") == TEST_KEY
    assert request.header("x-idempotency-key")
    assert fake.last_body()["phone_number"] == "+250788123456"


async def test_errors(aclient: AsyncMullaClient, fake: FakeTransport) -> None:
    fake.push_error(404, "NOT_FOUND", "No such charge")
    with pytest.raises(NotFoundError, match="No such charge"):
        await aclient.charges.retrieve("missing")


async def test_retries_with_async_sleep(fake: FakeTransport) -> None:
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    client = AsyncMullaClient(TEST_KEY, transport=fake, sleep=sleep)
    fake.push_error(503, "X", headers={"retry-after": "1"}).push_json({"id": "ch_1"})
    await client.charges.retrieve("ch_1")
    assert waits == [1.0]
    fake.assert_sent_count(2)


async def test_post_keeps_idempotency_key_on_retry(aclient: AsyncMullaClient, fake: FakeTransport) -> None:
    fake.push_connection_error(request_may_have_been_sent=False).push_json({"id": "po_1"})
    await aclient.payouts.initiate(provider="MTN_RW", amount=1, phone_number="+250788123456", reason="r")
    assert len({r.header("x-idempotency-key") for r in fake.requests}) == 1
    fake.assert_sent_count(2)


async def test_async_pagination(aclient: AsyncMullaClient, fake: FakeTransport) -> None:
    fake.push_json({"data": [{"id": "1"}], "total": 2, "page": 1, "limit": 1, "total_pages": 2})
    fake.push_json({"data": [{"id": "2"}], "total": 2, "page": 2, "limit": 1, "total_pages": 2})
    page = await aclient.invoices.list(status="PAID")
    assert isinstance(page, AsyncCollection)
    assert [i.id for i in page] == ["1"]
    ids = [invoice.id async for invoice in page]
    assert ids == ["1", "2"]


async def test_wait_for_final_status(fake: FakeTransport, sleeps: list[float]) -> None:
    client = make_async_client(fake, sleeps)
    fake.push_json({"id": "rc_1", "status": "PENDING"}).push_json({"id": "rc_1", "status": "FAILED"})
    recharge = await client.recharges.wait_for_final_status("rc_1", interval=3)
    assert recharge.is_final()
    assert sleeps == [3]


async def test_async_middleware_variants(fake: FakeTransport) -> None:
    order: list[str] = []

    async def fn(request: Request, next: Any) -> Response:
        order.append("fn")
        response: Response = await next(request)
        return response

    class Both:
        def handle(self, request: Request, next: Any) -> Response:
            raise AssertionError("sync path must not run")

        async def handle_async(self, request: Request, next: Any) -> Response:
            order.append("obj")
            response: Response = await next(request)
            return response

    client = make_async_client(fake, middleware=[fn, Both()])
    fake.push_json({"id": "ch_1"})
    await client.charges.retrieve("ch_1")
    assert order == ["fn", "obj"]


async def test_sync_only_middleware_object_is_rejected(fake: FakeTransport) -> None:
    class SyncOnly:
        def handle(self, request: Request, next: Any) -> Response:
            response: Response = next(request)
            return response

    with pytest.raises(InvalidArgumentError, match="handle_async"):
        make_async_client(fake, middleware=[SyncOnly()])


async def test_async_transport_and_context_manager() -> None:
    class Transport:
        def __init__(self) -> None:
            self.closed = False

        async def send(self, request: Request) -> Response:
            return Response.from_json({"id": "we_1", "url": "https://x.example"})

        async def aclose(self) -> None:
            self.closed = True

    transport = Transport()
    async with AsyncMullaClient(TEST_KEY, transport=transport) as client:
        endpoint = await client.webhook_endpoint.retrieve()
        assert endpoint.url == "https://x.example"
    assert transport.closed


async def test_every_async_service_exists(aclient: AsyncMullaClient, fake: FakeTransport) -> None:
    for _ in range(6):
        fake.push_json({"id": "x"})
    await aclient.checkout.retrieve("cs_1", "tok")
    await aclient.customers.blacklist("cus_1")
    await aclient.invoices.pay("inv_1", provider="MTN_RW", phone_number="0788123456")
    await aclient.reference_data.countries()
    await aclient.webhook_endpoint.test()
    await aclient.charges.create_checkout(
        amount=1, success_url="https://a.example", cancel_url="https://b.example"
    )
    fake.assert_sent_count(6)
