from __future__ import annotations

from datetime import datetime, timezone

import pytest

from mulla import (
    Charge,
    ChargeStatus,
    Collection,
    Customer,
    Invoice,
    InvoiceStatus,
    MullaClient,
    MullaObject,
    PaymentInitiation,
    PaymentStatus,
    PayoutStatus,
    Provider,
    WebhookEndpoint,
)
from mulla.models import parse_datetime
from mulla.testing import FakeTransport


def test_charge_hydration() -> None:
    charge = Charge(
        {
            "id": "ch_1",
            "amount": "1500.00",
            "fee_amount": 22.5,
            "provider": "MTN_RW",
            "status": "SUCCESSFUL",
            "metadata": {"order": "1"},
            "created_at": "2026-11-30T10:00:00Z",
            "brand_new_field": "kept",
        }
    )
    assert charge.amount == 1500
    assert isinstance(charge.amount, int)
    assert charge.fee_amount == 22.5
    assert charge.provider is Provider.MTN_RW
    assert charge.status is ChargeStatus.SUCCESSFUL
    assert charge.is_successful()
    assert charge.is_final()
    assert charge.created_at == datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)
    assert charge["brand_new_field"] == "kept"
    assert charge.get("missing", "d") == "d"
    assert "id" in charge
    assert charge.to_dict()["metadata"] == {"order": "1"}
    assert charge.reference is None


def test_unknown_enum_values_become_none() -> None:
    charge = Charge({"status": "REFUNDED", "provider": "MPESA"})
    assert charge.status is None
    assert charge.provider is None
    assert charge.raw["status"] == "REFUNDED"
    assert not charge.is_final()


def test_models_are_read_only() -> None:
    charge = Charge({"id": "ch_1"})
    with pytest.raises(AttributeError):
        charge.id = "other"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("text", "ok"),
    [
        ("2026-11-30T10:00:00.123456789Z", True),
        ("2026-11-30T10:00:00.1+02:00", True),
        ("2026-11-30", True),
        ("garbage", False),
        ("", False),
    ],
)
def test_parse_datetime(text: str, ok: bool) -> None:
    assert (parse_datetime(text) is not None) is ok


def test_customer_reads_camel_case() -> None:
    customer = Customer({"companyName": "Acme", "country_of_origin": "RW", "is_active": "true"})
    assert customer.company_name == "Acme"
    assert customer.country_of_origin == "RW"
    assert customer.is_active is True


def test_invoice_items_and_relations() -> None:
    invoice = Invoice(
        {
            "status": "PAID",
            "customer": {"id": "cus_1", "full_name": "A"},
            "items": [{"name": "x", "quantity": "2", "unit_price": 10}],
            "total_amount": 20,
        }
    )
    assert invoice.is_paid()
    assert invoice.customer == "cus_1"
    assert invoice.items[0].quantity == 2
    assert invoice.items[0].name == "x"
    assert Invoice({"customer": "cus_2"}).customer == "cus_2"


def test_payment_initiation() -> None:
    result = PaymentInitiation(
        {"payment": {"id": "tx_1", "status": "PROCESSING"}, "message": "Approve on phone"}
    )
    assert result.payment is not None
    assert result.payment.status is PaymentStatus.PROCESSING
    assert not result.payment.is_final()


def test_webhook_endpoint_repr_hides_secret() -> None:
    endpoint = WebhookEndpoint({"id": "we_1", "secret": "whsec_x", "events": ["charge.success"]})
    assert endpoint.secret == "whsec_x"
    assert "whsec_x" not in repr(endpoint)


def test_mulla_object_attribute_access() -> None:
    bank = MullaObject({"name": "Bank of Kigali", "swift": "BKIGRWRW"})
    assert bank.name == "Bank of Kigali"
    assert bank["swift"] == "BKIGRWRW"
    with pytest.raises(AttributeError):
        _ = bank.nope


@pytest.mark.parametrize(
    ("status", "final", "success"),
    [
        (ChargeStatus.PENDING, False, False),
        (ChargeStatus.EXPIRED, True, False),
        (PayoutStatus.COMPLETED, True, True),
        (PayoutStatus.SCHEDULED, False, False),
        (InvoiceStatus.CANCELLED, True, False),
        (PaymentStatus.SUCCESSFUL, True, True),
    ],
)
def test_status_helpers(status: ChargeStatus, final: bool, success: bool) -> None:
    assert status.is_final() is final
    assert status.is_successful() is success
    assert status == status.value


def test_collection_bare_list() -> None:
    page = Collection.from_response(Charge, [{"id": "a"}, {"id": "b"}])
    assert len(page) == 2
    assert page.total == 2
    assert not page.has_more()
    assert [c.id for c in page] == ["a", "b"]


def test_collection_total_pages_fallback() -> None:
    page = Collection.from_response(Charge, {"data": [{"id": "a"}], "total": 25, "limit": 10, "page": 1})
    assert page.total_pages == 3


def test_auto_pagination(fake: FakeTransport, client: MullaClient) -> None:
    fake.push_json({"data": [{"id": "1"}, {"id": "2"}], "total": 5, "page": 1, "limit": 2, "total_pages": 3})
    fake.push_json({"data": [{"id": "3"}, {"id": "4"}], "total": 5, "page": 2, "limit": 2, "total_pages": 3})
    fake.push_json({"data": [{"id": "5"}], "total": 5, "page": 3, "limit": 2, "total_pages": 3})
    page = client.charges.list(status="SUCCESSFUL", limit=2)
    assert page.has_more()
    assert [c.id for c in page] == ["1", "2", "3", "4", "5"]
    assert "page=3" in fake.last_request().url
    assert "status=SUCCESSFUL" in fake.last_request().url
    fake.assert_sent_count(3)


def test_iteration_stops_on_empty_page(fake: FakeTransport, client: MullaClient) -> None:
    fake.push_json({"data": [{"id": "1"}], "total": 10, "page": 1, "limit": 1, "total_pages": 10})
    fake.push_json({"data": [], "total": 10, "page": 2, "limit": 1, "total_pages": 10})
    assert [c.id for c in client.charges.list()] == ["1"]


def test_next_page_and_first(fake: FakeTransport, client: MullaClient) -> None:
    fake.push_json({"data": [{"id": "1"}], "total": 2, "page": 1, "limit": 1})
    fake.push_json({"data": [{"id": "2"}], "total": 2, "page": 2, "limit": 1})
    page = client.charges.list()
    assert page.first() is not None
    second = page.next_page()
    assert second is not None
    assert second.first() is not None
    assert second.next_page() is None
