"""Every endpoint: method, path, body and query must be byte-identical to the other Mulla SDKs."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Callable
from urllib.parse import parse_qs, urlsplit

import pytest

from mulla import (
    Charge,
    CheckoutSession,
    Customer,
    InvalidArgumentError,
    Invoice,
    InvoiceStatus,
    MullaClient,
    MullaObject,
    PaymentInitiation,
    PaymentTransaction,
    Payout,
    Provider,
    Recharge,
    WebhookEndpoint,
    WebhookTestResult,
)
from mulla.testing import FakeTransport
from tests.conftest import BASE, make_client


def _path(url: str) -> str:
    return urlsplit(url).path.replace("/gateway/v1", "")


def _query(url: str) -> dict[str, list[str]]:
    return parse_qs(urlsplit(url).query)


Case = tuple[Callable[[MullaClient], Any], str, str, Any, type]

CASES: list[Case] = [
    (
        lambda c: c.charges.initiate(
            provider=Provider.MTN_RW, amount=1500, phone_number="0788123456", reason="R"
        ),
        "POST",
        "/charges/initiate",
        {"provider": "MTN_RW", "amount": 1500, "phone_number": "+250788123456", "reason": "R"},
        Charge,
    ),
    (
        lambda c: c.charges.create_checkout(
            {"amount": 5000, "success_url": "https://s.example/ok", "cancel_url": "https://s.example/no"}
        ),
        "POST",
        "/charges/checkout",
        {"amount": 5000, "success_url": "https://s.example/ok", "cancel_url": "https://s.example/no"},
        CheckoutSession,
    ),
    (lambda c: c.charges.retrieve("ch_1"), "GET", "/charges/ch_1", None, Charge),
    (lambda c: c.checkout.retrieve("cs_1", "tok"), "GET", "/checkout/cs_1", None, CheckoutSession),
    (
        lambda c: c.checkout.pay("cs_1", "tok", provider="AIRTEL_RW", phone_number="0731234567"),
        "POST",
        "/checkout/cs_1/pay",
        {"provider": "AIRTEL_RW", "phone_number": "+250731234567"},
        CheckoutSession,
    ),
    (
        lambda c: c.payouts.initiate(
            provider="MTN_RW", amount=100, phone_number="+250788123456", reason="Pay"
        ),
        "POST",
        "/payouts/initiate",
        {"provider": "MTN_RW", "amount": 100, "phone_number": "+250788123456", "reason": "Pay"},
        Payout,
    ),
    (lambda c: c.payouts.retrieve("po_1"), "GET", "/payouts/po_1", None, Payout),
    (
        lambda c: c.recharges.initiate(provider="MTN_RW", amount=100, phone_number="788123456"),
        "POST",
        "/recharge/initiate",
        {"provider": "MTN_RW", "amount": 100, "phone_number": "+250788123456"},
        Recharge,
    ),
    (lambda c: c.recharges.retrieve("rc_1"), "GET", "/recharge/rc_1", None, Recharge),
    (
        lambda c: c.invoices.create(
            customer={"id": "cus_1"},
            items=[{"name": "Item", "unit_price": 1000}],
            due_date=date(2026, 12, 31),
        ),
        "POST",
        "/invoices",
        {
            "customer": {"id": "cus_1"},
            "items": [{"name": "Item", "unit_price": 1000, "quantity": 1}],
            "due_date": "2026-12-31",
        },
        Invoice,
    ),
    (lambda c: c.invoices.retrieve("inv_1"), "GET", "/invoices/inv_1", None, Invoice),
    (
        lambda c: c.invoices.update("inv_1", notes="Thanks"),
        "PATCH",
        "/invoices/inv_1",
        {"notes": "Thanks"},
        Invoice,
    ),
    (
        lambda c: c.invoices.update_status("inv_1", InvoiceStatus.CANCELLED),
        "PATCH",
        "/invoices/inv_1/status",
        {"status": "CANCELLED"},
        Invoice,
    ),
    (
        lambda c: c.invoices.retrieve_payment("inv_1", "tx_1"),
        "GET",
        "/invoices/inv_1/payments/tx_1",
        None,
        PaymentTransaction,
    ),
    (lambda c: c.invoices.retrieve_public("inv_1"), "GET", "/invoice/inv_1", None, Invoice),
    (
        lambda c: c.invoices.pay("inv_1", provider="MTN_RW", phone_number="0788123456"),
        "POST",
        "/invoice/inv_1/pay",
        {"provider": "MTN_RW", "phone_number": "+250788123456"},
        PaymentInitiation,
    ),
    (
        lambda c: c.customers.create(full_name="Aline", phone="0788123456"),
        "POST",
        "/customers",
        {"full_name": "Aline", "phone": "0788123456"},
        Customer,
    ),
    (lambda c: c.customers.retrieve("cus_1"), "GET", "/customers/cus_1", None, Customer),
    (
        lambda c: c.customers.update("cus_1", {"full_name": "Aline U"}),
        "PATCH",
        "/customers/cus_1",
        {"full_name": "Aline U"},
        Customer,
    ),
    (lambda c: c.customers.blacklist("cus_1"), "PATCH", "/customers/cus_1/blacklist", {}, MullaObject),
    (lambda c: c.customers.whitelist("cus_1"), "PATCH", "/customers/cus_1/whitelist", {}, MullaObject),
    (
        lambda c: c.webhook_endpoint.create("https://s.example/hook"),
        "POST",
        "/webhooks",
        {"url": "https://s.example/hook", "is_active": True},
        WebhookEndpoint,
    ),
    (lambda c: c.webhook_endpoint.retrieve(), "GET", "/webhooks", None, WebhookEndpoint),
    (
        lambda c: c.webhook_endpoint.update(is_active=False),
        "PATCH",
        "/webhooks",
        {"is_active": False},
        WebhookEndpoint,
    ),
    (lambda c: c.webhook_endpoint.rotate_secret(), "POST", "/webhooks/rotate-secret", {}, WebhookEndpoint),
    (lambda c: c.webhook_endpoint.test(), "POST", "/webhooks/test", {}, WebhookTestResult),
]


@pytest.mark.parametrize(("call", "method", "path", "body", "model"), CASES)
def test_endpoint(
    client: MullaClient,
    fake: FakeTransport,
    call: Callable[[MullaClient], Any],
    method: str,
    path: str,
    body: Any,
    model: type,
) -> None:
    fake.push_json({"id": "x_1"})
    result = call(client)
    request = fake.last_request()
    assert request.method == method
    assert _path(request.url) == path
    assert request.url.startswith(BASE)
    assert request.json() == body
    assert isinstance(result, model)


@pytest.mark.parametrize(
    ("call", "path", "query"),
    [
        (
            lambda c: c.charges.list(status="SUCCESSFUL", page=2, limit=10),
            "/charges",
            {"status": ["SUCCESSFUL"], "page": ["2"], "limit": ["10"]},
        ),
        (lambda c: c.payouts.list({"keyword": "rent"}), "/payouts", {"keyword": ["rent"]}),
        (lambda c: c.recharges.list(), "/recharge", {}),
        (
            lambda c: c.invoices.list(customer="cus_1", sortDirection="DESC"),
            "/invoices",
            {"customer": ["cus_1"], "sortDirection": ["DESC"]},
        ),
        (lambda c: c.customers.list(is_active=True), "/customers", {"is_active": ["true"]}),
        (lambda c: c.reference_data.banks(country="RW"), "/banks", {"country": ["RW"]}),
        (
            lambda c: c.reference_data.bank_branches(swift="BKIGRWRW"),
            "/banks/branches",
            {"swift": ["BKIGRWRW"]},
        ),
        (lambda c: c.reference_data.countries(is_supported=False), "/countries", {"is_supported": ["false"]}),
        (lambda c: c.reference_data.currencies(code="RWF"), "/currencies", {"code": ["RWF"]}),
        (lambda c: c.reference_data.scopes(), "/scopes", {}),
        (lambda c: c.invoices.list_payments("inv_1"), "/invoices/inv_1/payments", {}),
    ],
)
def test_list_endpoints(
    client: MullaClient,
    fake: FakeTransport,
    call: Callable[[MullaClient], Any],
    path: str,
    query: dict[str, list[str]],
) -> None:
    fake.push_json({"data": [], "total": 0, "page": 1, "limit": 10})
    call(client)
    request = fake.last_request()
    assert request.method == "GET"
    assert _path(request.url) == path
    assert _query(request.url) == query


def test_list_dates_and_none_filters(client: MullaClient, fake: FakeTransport) -> None:
    fake.push_json([])
    client.charges.list(start_date=datetime(2026, 11, 1, tzinfo=timezone.utc), end_date=None)
    assert _query(fake.last_request().url) == {"start_date": ["2026-11-01T00:00:00+00:00"]}


def test_checkout_token_is_sent_and_encoded(client: MullaClient, fake: FakeTransport) -> None:
    fake.push_json({"id": "cs_1"})
    client.checkout.retrieve("cs_1", "a b&c")
    assert "token=a%20b%26c" in fake.last_request().url


def test_events_urls(client: MullaClient) -> None:
    assert client.checkout.events_url("cs_1", "tok") == f"{BASE}/checkout/cs_1/events?token=tok"
    assert client.invoices.events_url("inv/1") == f"{BASE}/invoice/inv%2F1/events"


@pytest.mark.parametrize("bad", ["", "  ", ".", ".."])
def test_ids_are_guarded(client: MullaClient, fake: FakeTransport, bad: str) -> None:
    with pytest.raises(InvalidArgumentError):
        client.charges.retrieve(bad)
    fake.assert_nothing_sent()


def test_ids_are_url_encoded(client: MullaClient, fake: FakeTransport) -> None:
    fake.push_json({"id": "x"})
    client.charges.retrieve("../admin?x=1")
    assert fake.last_request().url == f"{BASE}/charges/..%2Fadmin%3Fx%3D1"


@pytest.mark.parametrize(
    ("call", "message"),
    [
        (lambda c: c.charges.initiate(provider="MTN_RW", amount=100), "phone_number"),
        (lambda c: c.charges.create_checkout(amount=100, success_url="https://x.example"), "cancel_url"),
        (lambda c: c.payouts.initiate(provider="MTN_RW", amount=1, phone_number="+250788123456"), "reason"),
        (lambda c: c.invoices.create(customer={"id": "c"}, items=[]), "at least one item"),
        (lambda c: c.invoices.create(customer={"id": "c"}, items=[{"name": "x"}]), "unit_price"),
        (lambda c: c.invoices.create(customer="", items=[{"name": "x", "unit_price": 1}]), "customer"),
        (lambda c: c.invoices.update("inv_1"), "at least one field"),
        (lambda c: c.invoices.update_status("inv_1", "PAID"), "ISSUED, CANCELLED, OVERDUE"),
        (lambda c: c.customers.create(email="a@b.c"), "full_name"),
        (lambda c: c.customers.update("cus_1", city="Kigali"), "full_name"),
        (lambda c: c.webhook_endpoint.create(), "webhook URL"),
        (lambda c: c.webhook_endpoint.update(secret="x"), "only accepts"),
        (lambda c: c.reference_data.banks(), "country"),
        (lambda c: c.reference_data.bank_branches(), "code"),
        (lambda c: c.checkout.retrieve("cs_1", ""), "token"),
        (lambda c: c.charges.wait_for_final_status("ch_1", interval=0), "interval"),
    ],
)
def test_validation_before_request(
    client: MullaClient, fake: FakeTransport, call: Callable[[MullaClient], Any], message: str
) -> None:
    with pytest.raises(InvalidArgumentError, match=message):
        call(client)
    fake.assert_nothing_sent()


def test_customer_id_shorthand(client: MullaClient, fake: FakeTransport) -> None:
    fake.push_json({"id": "inv_1"})
    client.invoices.create(customer="cus_1", items=[{"name": "x", "unit_price": 1, "quantity": 3}])
    assert fake.last_body()["customer"] == {"id": "cus_1"}
    assert fake.last_body()["items"][0]["quantity"] == 3


def test_webhook_url_option_is_default(fake: FakeTransport) -> None:
    client = make_client(fake, webhook_url="https://s.example/hook")
    fake.push_json({"id": "we_1"})
    client.webhook_endpoint.create(is_active=False)
    assert fake.last_body() == {"url": "https://s.example/hook", "is_active": False}


def test_keywords_override_dict(client: MullaClient, fake: FakeTransport) -> None:
    fake.push_json({"id": "ch_1"})
    client.charges.initiate({"provider": "MTN_RW", "amount": 1, "phone_number": "+250788123456"}, amount=2)
    assert fake.last_body()["amount"] == 2


def test_none_values_are_dropped(client: MullaClient, fake: FakeTransport) -> None:
    fake.push_json({"id": "ch_1"})
    client.charges.initiate(
        provider="MTN_RW", amount=1, phone_number="+250788123456", reason=None, metadata={"a": None, "b": 1}
    )
    assert fake.last_body() == {
        "provider": "MTN_RW",
        "amount": 1,
        "phone_number": "+250788123456",
        "metadata": {"b": 1},
    }


def test_wait_for_final_status(client: MullaClient, fake: FakeTransport, sleeps: list[float]) -> None:
    fake.push_json({"id": "ch_1", "status": "PENDING"}).push_json(
        {"id": "ch_1", "status": "PENDING"}
    ).push_json({"id": "ch_1", "status": "SUCCESSFUL"})
    charge = client.charges.wait_for_final_status("ch_1", interval=2)
    assert charge.is_successful()
    assert sleeps == [2, 2]


def test_wait_for_final_status_times_out(client: MullaClient, fake: FakeTransport) -> None:
    fake.push_json({"id": "po_1", "status": "PENDING"})
    payout = client.payouts.wait_for_final_status("po_1", timeout=0)
    assert payout.status is not None
    assert not payout.is_final()
    fake.assert_sent_count(1)
