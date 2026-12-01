"""Runs against the real sandbox. Skipped unless MULLA_SECRET_KEY is set (an sk_test_ key only).

MULLA_SECRET_KEY=sk_test_... pytest tests/integration
MULLA_TEST_PHONE=+2507...   also sends a real (sandbox) charge prompt
MULLA_BASE_URL=...          overrides the server
"""

from __future__ import annotations

import os

import pytest

from mulla import AsyncMullaClient, Charge, InvalidRequestError, MullaClient, NotFoundError

KEY = os.environ.get("MULLA_SECRET_KEY", "")
BASE_URL = os.environ.get("MULLA_BASE_URL") or None
PHONE = os.environ.get("MULLA_TEST_PHONE")

pytestmark = [
    pytest.mark.skipif(not KEY, reason="MULLA_SECRET_KEY is not set"),
    pytest.mark.skipif(KEY.startswith("sk_live_"), reason="integration tests only run with sk_test_ keys"),
]


@pytest.fixture
def client() -> MullaClient:
    return MullaClient(KEY, base_url=BASE_URL)


def test_list_charges(client: MullaClient) -> None:
    page = client.charges.list(limit=5)
    assert page.page >= 1
    for charge in page.data:
        assert isinstance(charge, Charge)


def test_missing_charge_is_not_found(client: MullaClient) -> None:
    with pytest.raises((NotFoundError, InvalidRequestError)):
        client.charges.retrieve("00000000-0000-4000-8000-000000000000")


def test_validation_error_has_code(client: MullaClient) -> None:
    with pytest.raises(InvalidRequestError) as info:
        client.charges.initiate(provider="MTN_RW", amount=-1, phone_number="+250788123456")
    assert info.value.error_code


def test_reference_data(client: MullaClient) -> None:
    assert client.reference_data.currencies() is not None


@pytest.mark.skipif(not PHONE, reason="MULLA_TEST_PHONE is not set")
def test_initiate_charge(client: MullaClient) -> None:
    charge = client.charges.initiate(
        provider="MTN_RW", amount=100, phone_number=PHONE or "", reason="SDK test"
    )
    assert charge.id
    assert client.charges.retrieve(charge.id).id == charge.id


async def test_async_client() -> None:
    async with AsyncMullaClient(KEY, base_url=BASE_URL) as client:
        page = await client.charges.list(limit=1)
        assert page.page >= 1
