"""Typed API resources. Every attribute is optional: the API may omit fields."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from ..enums import (
    ChargeStatus,
    Currency,
    InvoiceStatus,
    PaymentStatus,
    PayoutStatus,
    Provider,
    RechargeStatus,
)
from ._base import (
    BaseModel,
    Number,
    _bool,
    _date,
    _dict,
    _enum,
    _int,
    _list,
    _money,
    _relation_id,
    _str,
)


class Charge(BaseModel):
    """A mobile money charge. Final once ``SUCCESSFUL``, ``FAILED`` or ``EXPIRED``."""

    id: str | None
    reference: str | None
    amount: Number | None
    fee_amount: Number | None
    net_amount: Number | None
    additional_fee: Number | None
    currency: str | None
    phone_number: str | None
    provider: Provider | None
    status: ChargeStatus | None
    reason: str | None
    application: str | None
    notes: str | None
    billing_details: dict[str, Any] | None
    shipping_details: dict[str, Any] | None
    metadata: dict[str, Any] | None
    failure_code: str | None
    failure_message: str | None
    expires_at: datetime | None
    created_at: datetime | None

    def _hydrate(self, d: Mapping[str, Any]) -> None:
        self._set(
            id=_str(d, "id"),
            reference=_str(d, "reference"),
            amount=_money(d, "amount"),
            fee_amount=_money(d, "fee_amount"),
            net_amount=_money(d, "net_amount"),
            additional_fee=_money(d, "additional_fee"),
            currency=_str(d, "currency"),
            phone_number=_str(d, "phone_number"),
            provider=_enum(d, "provider", Provider),
            status=_enum(d, "status", ChargeStatus),
            reason=_str(d, "reason"),
            application=_str(d, "application"),
            notes=_str(d, "notes"),
            billing_details=_dict(d, "billing_details"),
            shipping_details=_dict(d, "shipping_details"),
            metadata=_dict(d, "metadata"),
            failure_code=_str(d, "failure_code"),
            failure_message=_str(d, "failure_message"),
            expires_at=_date(d, "expires_at"),
            created_at=_date(d, "created_at"),
        )

    def is_pending(self) -> bool:
        return self.status is ChargeStatus.PENDING

    def is_successful(self) -> bool:
        return self.status is ChargeStatus.SUCCESSFUL

    def is_final(self) -> bool:
        return self.status is not None and self.status.is_final()


class CheckoutSession(BaseModel):
    """A hosted checkout. Redirect the customer to ``checkout_url`` (returned on create only)."""

    id: str | None
    charge: str | None
    reference: str | None
    amount: Number | None
    fee_amount: Number | None
    net_amount: Number | None
    currency: str | None
    reason: str | None
    phone_number: str | None
    provider: Provider | None
    status: ChargeStatus | None
    success_url: str | None
    cancel_url: str | None
    checkout_url: str | None
    token: str | None
    merchant: dict[str, Any] | None
    expires_at: datetime | None

    def _hydrate(self, d: Mapping[str, Any]) -> None:
        self._set(
            id=_str(d, "id"),
            charge=_relation_id(d, "charge"),
            reference=_str(d, "reference"),
            amount=_money(d, "amount"),
            fee_amount=_money(d, "fee_amount"),
            net_amount=_money(d, "net_amount"),
            currency=_str(d, "currency"),
            reason=_str(d, "reason"),
            phone_number=_str(d, "phone_number"),
            provider=_enum(d, "provider", Provider),
            status=_enum(d, "status", ChargeStatus),
            success_url=_str(d, "success_url"),
            cancel_url=_str(d, "cancel_url"),
            checkout_url=_str(d, "checkout_url"),
            token=_str(d, "token"),
            merchant=_dict(d, "merchant"),
            expires_at=_date(d, "expires_at"),
        )

    def is_final(self) -> bool:
        return self.status is not None and self.status.is_final()

    def is_successful(self) -> bool:
        return self.status is ChargeStatus.SUCCESSFUL


class Customer(BaseModel):
    id: str | None
    full_name: str | None
    email: str | None
    phone: str | None
    address: str | None
    company_name: str | None
    country_of_origin: str | None
    city: str | None
    metadata: dict[str, Any] | None
    is_active: bool | None
    created_at: datetime | None

    def _hydrate(self, d: Mapping[str, Any]) -> None:
        # The API returns some customer fields in camelCase.
        self._set(
            id=_str(d, "id"),
            full_name=_str(d, "full_name"),
            email=_str(d, "email"),
            phone=_str(d, "phone"),
            address=_str(d, "address"),
            company_name=_str(d, "companyName") or _str(d, "company_name"),
            country_of_origin=_str(d, "countryOfOrigin") or _str(d, "country_of_origin"),
            city=_str(d, "city"),
            metadata=_dict(d, "metadata"),
            is_active=_bool(d, "is_active"),
            created_at=_date(d, "created_at"),
        )


class InvoiceItem(BaseModel):
    id: str | None
    name: str | None
    description: str | None
    image_url: str | None
    quantity: int | None
    unit_price: Number | None
    amount: Number | None
    tax_rate: Number | None
    tax_amount: Number | None

    def _hydrate(self, d: Mapping[str, Any]) -> None:
        self._set(
            id=_str(d, "id"),
            name=_str(d, "name"),
            description=_str(d, "description"),
            image_url=_str(d, "image_url"),
            quantity=_int(d, "quantity"),
            unit_price=_money(d, "unit_price"),
            amount=_money(d, "amount"),
            tax_rate=_money(d, "tax_rate"),
            tax_amount=_money(d, "tax_amount"),
        )


class Invoice(BaseModel):
    id: str | None
    invoice_number: str | None
    status: InvoiceStatus | None
    customer: str | None
    customer_name: str | None
    customer_email: str | None
    customer_phone: str | None
    subtotal: Number | None
    tax_amount: Number | None
    discount_amount: Number | None
    total_amount: Number | None
    fee_amount: Number | None
    currency: str | None
    notes: str | None
    application: str | None
    metadata: dict[str, Any] | None
    items: list[InvoiceItem]
    merchant: dict[str, Any] | None
    issue_date: datetime | None
    due_date: datetime | None
    created_at: datetime | None

    def _hydrate(self, d: Mapping[str, Any]) -> None:
        self._set(
            id=_str(d, "id"),
            invoice_number=_str(d, "invoice_number"),
            status=_enum(d, "status", InvoiceStatus),
            customer=_relation_id(d, "customer"),
            customer_name=_str(d, "customer_name"),
            customer_email=_str(d, "customer_email"),
            customer_phone=_str(d, "customer_phone"),
            subtotal=_money(d, "subtotal"),
            tax_amount=_money(d, "tax_amount"),
            discount_amount=_money(d, "discount_amount"),
            total_amount=_money(d, "total_amount"),
            fee_amount=_money(d, "fee_amount"),
            currency=_str(d, "currency"),
            notes=_str(d, "notes"),
            application=_str(d, "application"),
            metadata=_dict(d, "metadata"),
            items=[InvoiceItem(i) for i in _list(d, "items") if isinstance(i, Mapping)],
            merchant=_dict(d, "merchant"),
            issue_date=_date(d, "issue_date"),
            due_date=_date(d, "due_date"),
            created_at=_date(d, "created_at"),
        )

    def is_paid(self) -> bool:
        return self.status is InvoiceStatus.PAID

    def is_final(self) -> bool:
        return self.status is not None and self.status.is_final()


class PaymentTransaction(BaseModel):
    id: str | None
    transaction_id: str | None
    provider: Provider | None
    amount: Number | None
    fee_amount: Number | None
    currency: str | None
    customer_phone: str | None
    status: PaymentStatus | None
    failure_reason: str | None
    created_at: datetime | None
    completed_at: datetime | None

    def _hydrate(self, d: Mapping[str, Any]) -> None:
        self._set(
            id=_str(d, "id"),
            transaction_id=_str(d, "transaction_id"),
            provider=_enum(d, "provider", Provider),
            amount=_money(d, "amount"),
            fee_amount=_money(d, "fee_amount"),
            currency=_str(d, "currency"),
            customer_phone=_str(d, "customer_phone"),
            status=_enum(d, "status", PaymentStatus),
            failure_reason=_str(d, "failure_reason"),
            created_at=_date(d, "created_at"),
            completed_at=_date(d, "completed_at"),
        )

    def is_successful(self) -> bool:
        return self.status is PaymentStatus.SUCCESSFUL

    def is_final(self) -> bool:
        return self.status is not None and self.status.is_final()


class PaymentInitiation(BaseModel):
    """Returned by ``invoices.pay``: the payment started and what to tell the customer."""

    payment: PaymentTransaction | None
    message: str | None
    instructions: str | None

    def _hydrate(self, d: Mapping[str, Any]) -> None:
        payment = d.get("payment")
        self._set(
            payment=PaymentTransaction(payment) if isinstance(payment, Mapping) else None,
            message=_str(d, "message"),
            instructions=_str(d, "instructions"),
        )


class Payout(BaseModel):
    id: str | None
    provider: Provider | None
    amount: Number | None
    fee_amount: Number | None
    net_amount: Number | None
    currency: str | None
    phone_number: str | None
    reason: str | None
    status: PayoutStatus | None
    failure_code: str | None
    failure_message: str | None
    approved_at: datetime | None
    scheduled_at: datetime | None
    completed_at: datetime | None
    expires_at: datetime | None
    created_at: datetime | None

    def _hydrate(self, d: Mapping[str, Any]) -> None:
        self._set(
            id=_str(d, "id"),
            provider=_enum(d, "provider", Provider),
            amount=_money(d, "amount"),
            fee_amount=_money(d, "fee_amount"),
            net_amount=_money(d, "net_amount"),
            currency=_str(d, "currency"),
            phone_number=_str(d, "phone_number"),
            reason=_str(d, "reason"),
            status=_enum(d, "status", PayoutStatus),
            failure_code=_str(d, "failure_code"),
            failure_message=_str(d, "failure_message"),
            approved_at=_date(d, "approved_at"),
            scheduled_at=_date(d, "scheduled_at"),
            completed_at=_date(d, "completed_at"),
            expires_at=_date(d, "expires_at"),
            created_at=_date(d, "created_at"),
        )

    def is_successful(self) -> bool:
        return self.status is PayoutStatus.COMPLETED

    def is_final(self) -> bool:
        return self.status is not None and self.status.is_final()


class Recharge(BaseModel):
    id: str | None
    reference: str | None
    amount: Number | None
    fee_amount: Number | None
    net_amount: Number | None
    phone_number: str | None
    provider: Provider | None
    status: RechargeStatus | None
    metadata: dict[str, Any] | None
    failure_code: str | None
    failure_message: str | None
    created_at: datetime | None

    def _hydrate(self, d: Mapping[str, Any]) -> None:
        self._set(
            id=_str(d, "id"),
            reference=_str(d, "reference"),
            amount=_money(d, "amount"),
            fee_amount=_money(d, "fee_amount"),
            net_amount=_money(d, "net_amount"),
            phone_number=_str(d, "phone_number"),
            provider=_enum(d, "provider", Provider),
            status=_enum(d, "status", RechargeStatus),
            metadata=_dict(d, "metadata"),
            failure_code=_str(d, "failure_code"),
            failure_message=_str(d, "failure_message"),
            created_at=_date(d, "created_at"),
        )

    def is_successful(self) -> bool:
        return self.status is RechargeStatus.SUCCESSFUL

    def is_final(self) -> bool:
        return self.status is not None and self.status.is_final()


class WebhookEndpoint(BaseModel):
    """Your webhook endpoint. ``secret`` is shown in full only on create and rotate_secret."""

    id: str | None
    url: str | None
    secret: str | None
    is_active: bool | None
    events: list[str]
    egress_ips: list[str]
    signature_header: str | None
    signature_algorithm: str | None
    created_at: datetime | None

    def _hydrate(self, d: Mapping[str, Any]) -> None:
        self._set(
            id=_str(d, "id"),
            url=_str(d, "url"),
            secret=_str(d, "secret"),
            is_active=_bool(d, "is_active"),
            events=[str(e) for e in _list(d, "events")],
            egress_ips=[str(e) for e in _list(d, "egress_ips")],
            signature_header=_str(d, "signature_header"),
            signature_algorithm=_str(d, "signature_algorithm"),
            created_at=_date(d, "created_at"),
        )

    def __repr__(self) -> str:
        return f"WebhookEndpoint(id={self.id!r}, url={self.url!r}, is_active={self.is_active!r})"


class WebhookTestResult(BaseModel):
    ok: bool
    status_code: int | None
    response_body: str | None
    error: str | None

    def _hydrate(self, d: Mapping[str, Any]) -> None:
        self._set(
            ok=bool(_bool(d, "ok")),
            status_code=_int(d, "status_code"),
            response_body=_str(d, "response_body"),
            error=_str(d, "error"),
        )


__all__ = [
    "Charge",
    "CheckoutSession",
    "Currency",
    "Customer",
    "Invoice",
    "InvoiceItem",
    "PaymentInitiation",
    "PaymentTransaction",
    "Payout",
    "Recharge",
    "WebhookEndpoint",
    "WebhookTestResult",
]
