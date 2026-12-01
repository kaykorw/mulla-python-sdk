from __future__ import annotations

import pytest

from mulla import Provider, is_rwandan_mobile_number, normalize_phone_number, provider_for_phone_number


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("0788123456", "+250788123456"),
        ("0788 123 456", "+250788123456"),
        ("078-812-3456", "+250788123456"),
        ("(078) 812 3456", "+250788123456"),
        ("788123456", "+250788123456"),
        ("250788123456", "+250788123456"),
        ("+250788123456", "+250788123456"),
        ("+250 788 123 456", "+250788123456"),
        ("+250 0788123456", "+250788123456"),
        ("  0731234567 ", "+250731234567"),
        ("+256772123456", "+256772123456"),
        ("12345", "12345"),
        ("not a phone", "not a phone"),
    ],
)
def test_normalize(given: str, expected: str) -> None:
    assert normalize_phone_number(given) == expected


@pytest.mark.parametrize(
    ("phone", "provider"),
    [
        ("0788123456", Provider.MTN_RW),
        ("0798123456", Provider.MTN_RW),
        ("0728123456", Provider.AIRTEL_RW),
        ("+250731234567", Provider.AIRTEL_RW),
        ("0748123456", None),
        ("+256772123456", None),
    ],
)
def test_provider_for_phone(phone: str, provider: Provider | None) -> None:
    assert provider_for_phone_number(phone) is provider
    assert is_rwandan_mobile_number(phone) is (provider is not None)
