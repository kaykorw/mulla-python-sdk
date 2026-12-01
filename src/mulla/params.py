"""Typed request parameters and phone number helpers.

Parameters are plain dicts with the API's own snake_case field names. The ``TypedDict`` classes
below only exist so your editor and type checker know every field::

    client.charges.initiate({"provider": "MTN_RW", "amount": 1500, "phone_number": "0788123456"})

Every ``phone_number`` parameter is normalised to the ``+250...`` format the API requires.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from datetime import date, datetime
from typing import Any, TypedDict, Union

from .enums import Currency, InvoiceStatus, Provider
from .errors import InvalidArgumentError

Number = Union[int, float]
DateLike = Union[str, date, datetime]

_SEPARATORS = re.compile(r"[\s().-]")


def normalize_phone_number(phone: str) -> str:
    """Returns the phone number in the ``+250XXXXXXXXX`` form the API requires.

    ``0788 123 456``, ``788123456``, ``250788123456`` and ``+250 788-123-456`` all become
    ``+250788123456``. Anything not recognisable as a Rwandan mobile number is returned trimmed, so
    the API can report it.
    """
    value = phone.strip()
    if value.startswith("+"):
        digits = _SEPARATORS.sub("", value[1:])
        # "+250 0788..." is a common slip: drop the extra national 0.
        match = re.fullmatch(r"2500(7\d{8})", digits)
        return f"+250{match.group(1)}" if match else f"+{digits}"
    digits = _SEPARATORS.sub("", value)
    if re.fullmatch(r"2507\d{8}", digits):
        return f"+{digits}"
    if re.fullmatch(r"07\d{8}", digits):
        return f"+25{digits}"
    if re.fullmatch(r"7\d{8}", digits):
        return f"+250{digits}"
    return value


def is_rwandan_mobile_number(phone: str) -> bool:
    """``True`` for MTN (078/079) and Airtel (072/073) numbers, in any common format."""
    return re.fullmatch(r"\+2507[2389]\d{7}", normalize_phone_number(phone)) is not None


def provider_for_phone_number(phone: str) -> Provider | None:
    """The network a Rwandan number belongs to: 078/079 are MTN, 072/073 are Airtel."""
    normalised = normalize_phone_number(phone)
    if not is_rwandan_mobile_number(normalised):
        return None
    return Provider.MTN_RW if normalised[5] in "89" else Provider.AIRTEL_RW


def _normalise_phone_fields(params: dict[str, Any]) -> dict[str, Any]:
    phone = params.get("phone_number")
    if isinstance(phone, str):
        params["phone_number"] = normalize_phone_number(phone)
    return params


def prepare(
    params: Mapping[str, Any] | None,
    *,
    required: Iterable[str] = (),
    label: str = "params",
) -> dict[str, Any]:
    """Copies, checks required fields and normalises phone numbers. Raises before any request."""
    if params is None:
        params = {}
    if not isinstance(params, Mapping):
        raise InvalidArgumentError(f"The {label} must be a dict.")
    body = {str(k): v for k, v in params.items()}
    missing = [key for key in required if body.get(key) is None or body.get(key) == ""]
    if missing:
        raise InvalidArgumentError(f"Missing required field(s) for {label}: {', '.join(missing)}.")
    return _normalise_phone_fields(body)


class CustomerRef(TypedDict):
    id: str


class _ChargeFields(TypedDict, total=False):
    currency: Currency | str
    reason: str
    application: str
    notes: str
    billing_details: dict[str, Any]
    shipping_details: dict[str, Any]
    metadata: dict[str, Any]
    customer: CustomerRef


class _InitiateChargeRequired(TypedDict):
    provider: Provider | str
    amount: Number
    phone_number: str


class InitiateChargeParams(_InitiateChargeRequired, _ChargeFields, total=False):
    """``charges.initiate``: prompt the customer's phone directly."""


class _CreateCheckoutRequired(TypedDict):
    amount: Number
    success_url: str
    cancel_url: str


class CreateCheckoutParams(_CreateCheckoutRequired, _ChargeFields, total=False):
    """``charges.create_checkout``: a hosted Mulla page where the customer picks a network."""


class ListFilters(TypedDict, total=False):
    status: str
    keyword: str
    start_date: DateLike
    end_date: DateLike
    sortField: str
    sortDirection: str
    page: int
    limit: int


class _CreatePayoutRequired(TypedDict):
    provider: Provider | str
    amount: Number
    phone_number: str
    reason: str


class CreatePayoutParams(_CreatePayoutRequired, total=False):
    metadata: dict[str, Any]


class _InitiateRechargeRequired(TypedDict):
    provider: Provider | str
    amount: Number
    phone_number: str


class InitiateRechargeParams(_InitiateRechargeRequired, total=False):
    reason: str
    metadata: dict[str, Any]


class _InvoiceItemRequired(TypedDict):
    name: str
    unit_price: Number


class InvoiceItemParams(_InvoiceItemRequired, total=False):
    quantity: int
    description: str
    tax_rate: Number
    image_url: str
    metadata: dict[str, Any]


class _InvoiceFields(TypedDict, total=False):
    invoice_number: str
    due_date: DateLike
    notes: str
    application: str
    billing_details: dict[str, Any]
    shipping_details: dict[str, Any]
    metadata: dict[str, Any]


class _CreateInvoiceRequired(TypedDict):
    customer: CustomerRef
    items: list[InvoiceItemParams]


class CreateInvoiceParams(_CreateInvoiceRequired, _InvoiceFields, total=False):
    pass


class UpdateInvoiceParams(_InvoiceFields, total=False):
    customer: CustomerRef
    items: list[InvoiceItemParams]


class InvoiceListFilters(ListFilters, total=False):
    customer: str


class _CustomerRequired(TypedDict):
    full_name: str


class CustomerParams(_CustomerRequired, total=False):
    email: str
    phone: str
    address: str
    company_name: str
    country_of_origin: str
    city: str
    metadata: dict[str, Any]


class CustomerListFilters(TypedDict, total=False):
    keyword: str
    is_active: bool
    sortField: str
    sortDirection: str
    page: int
    limit: int


class WebhookEndpointUpdate(TypedDict, total=False):
    url: str
    is_active: bool


INVOICE_STATUS_UPDATES = (InvoiceStatus.ISSUED, InvoiceStatus.CANCELLED, InvoiceStatus.OVERDUE)

__all__ = [
    "INVOICE_STATUS_UPDATES",
    "CreateCheckoutParams",
    "CreateInvoiceParams",
    "CreatePayoutParams",
    "CustomerListFilters",
    "CustomerParams",
    "CustomerRef",
    "InitiateChargeParams",
    "InitiateRechargeParams",
    "InvoiceItemParams",
    "InvoiceListFilters",
    "ListFilters",
    "UpdateInvoiceParams",
    "WebhookEndpointUpdate",
    "is_rwandan_mobile_number",
    "normalize_phone_number",
    "prepare",
    "provider_for_phone_number",
]
