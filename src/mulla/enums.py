from __future__ import annotations

from enum import Enum
from typing import TypeVar

_E = TypeVar("_E", bound="_StrEnum")


class _StrEnum(str, Enum):
    def __str__(self) -> str:
        return str(self.value)

    @classmethod
    def try_from(cls: type[_E], value: object) -> _E | None:
        if isinstance(value, cls):
            return value
        if isinstance(value, str):
            try:
                return cls(value)
            except ValueError:
                return None
        return None


class _Status(_StrEnum):
    def is_final(self) -> bool:
        return self.value in _FINAL.get(type(self).__name__, ())

    def is_successful(self) -> bool:
        return self.value in _SUCCESS.get(type(self).__name__, ())


class ApiScope(_StrEnum):
    CHARGES = "CHARGES"
    PAYOUTS = "PAYOUTS"
    INVOICES = "INVOICES"
    RECHARGES = "RECHARGES"
    CUSTOMERS = "CUSTOMERS"


class ChargeStatus(_Status):
    PENDING = "PENDING"
    SUCCESSFUL = "SUCCESSFUL"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"


class RechargeStatus(_Status):
    PENDING = "PENDING"
    SUCCESSFUL = "SUCCESSFUL"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"


class PayoutStatus(_Status):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    SCHEDULED = "SCHEDULED"
    EXPIRED = "EXPIRED"


class InvoiceStatus(_Status):
    ISSUED = "ISSUED"
    PENDING = "PENDING"
    PAID = "PAID"
    OVERDUE = "OVERDUE"
    CANCELLED = "CANCELLED"


class PaymentStatus(_Status):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    SUCCESSFUL = "SUCCESSFUL"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


_FINAL: dict[str, tuple[str, ...]] = {
    "ChargeStatus": ("SUCCESSFUL", "FAILED", "EXPIRED"),
    "RechargeStatus": ("SUCCESSFUL", "FAILED", "EXPIRED"),
    "PayoutStatus": ("COMPLETED", "FAILED", "REJECTED", "CANCELLED", "EXPIRED"),
    "InvoiceStatus": ("PAID", "CANCELLED"),
    "PaymentStatus": ("SUCCESSFUL", "FAILED", "CANCELLED", "EXPIRED"),
}
_SUCCESS: dict[str, tuple[str, ...]] = {
    "ChargeStatus": ("SUCCESSFUL",),
    "RechargeStatus": ("SUCCESSFUL",),
    "PayoutStatus": ("COMPLETED",),
    "InvoiceStatus": ("PAID",),
    "PaymentStatus": ("SUCCESSFUL",),
}


class Currency(_StrEnum):
    RWF = "RWF"
    USD = "USD"
    UGX = "UGX"
    KES = "KES"
    TZS = "TZS"
    BIF = "BIF"


class Provider(_StrEnum):
    MTN_RW = "MTN_RW"
    AIRTEL_RW = "AIRTEL_RW"

    @property
    def label(self) -> str:
        return "MTN Mobile Money" if self is Provider.MTN_RW else "Airtel Money"


class Language(_StrEnum):
    EN = "en"
    FR = "fr"
    RW = "rw"
    SW = "sw"


class WebhookEventType(_StrEnum):
    CHARGE_SUCCESS = "charge.success"
    CHARGE_FAILED = "charge.failed"
    CHARGE_EXPIRED = "charge.expired"
    PAYOUT_SUCCESS = "payout.success"
    PAYOUT_FAILED = "payout.failed"
    INVOICE_PAID = "invoice.paid"
    WEBHOOK_TEST = "webhook.test"
