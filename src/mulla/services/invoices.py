from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from .._http.request_options import RequestOptionsInput
from .._support.normalize import path_id
from ..enums import ApiScope, InvoiceStatus, Provider
from ..errors import InvalidArgumentError
from ..models import AsyncCollection, Collection, Invoice, PaymentInitiation, PaymentTransaction
from ..params import (
    INVOICE_STATUS_UPDATES,
    CreateInvoiceParams,
    InvoiceListFilters,
    UpdateInvoiceParams,
    normalize_phone_number,
    prepare,
)
from ._base import AsyncService, Call, ListCall, SyncService, merge, model_parser


def _items(items: Any, label: str) -> list[dict[str, Any]]:
    if not isinstance(items, (list, tuple)) or not items:
        raise InvalidArgumentError(f"{label} needs at least one item.")
    prepared = []
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise InvalidArgumentError(f"{label}: item {index} must be a dict.")
        row = prepare(item, required=("name", "unit_price"), label=f"{label} item {index}")
        row.setdefault("quantity", 1)
        prepared.append(row)
    return prepared


def _customer(value: Any, label: str) -> dict[str, Any]:
    if isinstance(value, str) and value:
        return {"id": value}
    if isinstance(value, Mapping) and value.get("id"):
        return dict(value)
    raise InvalidArgumentError(f'{label}: "customer" must be {{"id": "<customer id>"}} or a customer id.')


class _InvoiceCalls:
    SCOPE: ClassVar[ApiScope | None] = ApiScope.INVOICES

    @staticmethod
    def _create(
        params: Mapping[str, Any] | None, fields: Mapping[str, Any], options: RequestOptionsInput
    ) -> Call[Invoice]:
        body = prepare(merge(params, fields), required=("customer", "items"), label="invoices.create")
        body["customer"] = _customer(body["customer"], "invoices.create")
        body["items"] = _items(body["items"], "invoices.create")
        return Call("POST", "invoices", model_parser(Invoice), body=body, options=options)

    @staticmethod
    def _retrieve(invoice_id: str, options: RequestOptionsInput) -> Call[Invoice]:
        return Call(
            "GET", f"invoices/{path_id(invoice_id, 'invoice id')}", model_parser(Invoice), options=options
        )

    @staticmethod
    def _list_call(
        filters: Mapping[str, Any] | None, fields: Mapping[str, Any], options: RequestOptionsInput
    ) -> ListCall[Invoice]:
        return ListCall("invoices", Invoice, merge(filters, fields), options)

    @staticmethod
    def _update(
        invoice_id: str,
        params: Mapping[str, Any] | None,
        fields: Mapping[str, Any],
        options: RequestOptionsInput,
    ) -> Call[Invoice]:
        body = prepare(merge(params, fields), label="invoices.update")
        if not body:
            raise InvalidArgumentError("invoices.update needs at least one field to change.")
        if "customer" in body:
            body["customer"] = _customer(body["customer"], "invoices.update")
        if "items" in body:
            body["items"] = _items(body["items"], "invoices.update")
        return Call(
            "PATCH",
            f"invoices/{path_id(invoice_id, 'invoice id')}",
            model_parser(Invoice),
            body=body,
            options=options,
        )

    @staticmethod
    def _update_status(
        invoice_id: str, status: InvoiceStatus | str, options: RequestOptionsInput
    ) -> Call[Invoice]:
        resolved = InvoiceStatus.try_from(status)
        if resolved not in INVOICE_STATUS_UPDATES:
            allowed = ", ".join(s.value for s in INVOICE_STATUS_UPDATES)
            raise InvalidArgumentError(f"An invoice status can only be set to: {allowed}.")
        return Call(
            "PATCH",
            f"invoices/{path_id(invoice_id, 'invoice id')}/status",
            model_parser(Invoice),
            body={"status": resolved},
            options=options,
        )

    @staticmethod
    def _list_payments(invoice_id: str, options: RequestOptionsInput) -> ListCall[PaymentTransaction]:
        return ListCall(
            f"invoices/{path_id(invoice_id, 'invoice id')}/payments",
            PaymentTransaction,
            {},
            options,
            paged=False,
        )

    @staticmethod
    def _retrieve_payment(
        invoice_id: str, transaction_id: str, options: RequestOptionsInput
    ) -> Call[PaymentTransaction]:
        return Call(
            "GET",
            f"invoices/{path_id(invoice_id, 'invoice id')}/payments/{path_id(transaction_id, 'transaction id')}",
            model_parser(PaymentTransaction),
            options=options,
        )

    @staticmethod
    def _retrieve_public(invoice_id: str, options: RequestOptionsInput) -> Call[Invoice]:
        return Call(
            "GET", f"invoice/{path_id(invoice_id, 'invoice id')}", model_parser(Invoice), options=options
        )

    @staticmethod
    def _pay(
        invoice_id: str,
        provider: Provider | str,
        phone_number: str,
        notes: str | None,
        options: RequestOptionsInput,
    ) -> Call[PaymentInitiation]:
        if not provider or not phone_number:
            raise InvalidArgumentError("Missing required field(s) for invoices.pay: provider, phone_number.")
        body = {"provider": provider, "phone_number": normalize_phone_number(phone_number), "notes": notes}
        return Call(
            "POST",
            f"invoice/{path_id(invoice_id, 'invoice id')}/pay",
            model_parser(PaymentInitiation),
            body=body,
            options=options,
        )

    def events_url(self, invoice_id: str) -> str:
        """Server-Sent Events URL streaming this invoice's payment status (public, no key needed)."""
        config: Any = getattr(self, "_config")  # noqa: B009
        base: str = config.base_url
        return f"{base}/invoice/{path_id(invoice_id, 'invoice id')}/events"


class InvoicesService(_InvoiceCalls, SyncService):
    """Invoices your customers can pay by mobile money."""

    def create(
        self,
        params: CreateInvoiceParams | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Invoice:
        return self._run(self._create(params, fields, options))

    def retrieve(self, invoice_id: str, *, options: RequestOptionsInput = None) -> Invoice:
        return self._run(self._retrieve(invoice_id, options))

    def list(
        self,
        filters: InvoiceListFilters | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Collection[Invoice]:
        return self._list(self._list_call(filters, fields, options))

    def update(
        self,
        invoice_id: str,
        params: UpdateInvoiceParams | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Invoice:
        return self._run(self._update(invoice_id, params, fields, options))

    def update_status(
        self, invoice_id: str, status: InvoiceStatus | str, *, options: RequestOptionsInput = None
    ) -> Invoice:
        """Sets the status to ``ISSUED``, ``CANCELLED`` or ``OVERDUE``."""
        return self._run(self._update_status(invoice_id, status, options))

    def list_payments(
        self, invoice_id: str, *, options: RequestOptionsInput = None
    ) -> Collection[PaymentTransaction]:
        return self._list(self._list_payments(invoice_id, options))

    def retrieve_payment(
        self, invoice_id: str, transaction_id: str, *, options: RequestOptionsInput = None
    ) -> PaymentTransaction:
        return self._run(self._retrieve_payment(invoice_id, transaction_id, options))

    def retrieve_public(self, invoice_id: str, *, options: RequestOptionsInput = None) -> Invoice:
        """The invoice as the paying customer sees it."""
        return self._run(self._retrieve_public(invoice_id, options))

    def pay(
        self,
        invoice_id: str,
        *,
        provider: Provider | str,
        phone_number: str,
        notes: str | None = None,
        options: RequestOptionsInput = None,
    ) -> PaymentInitiation:
        """Sends the payment prompt for an invoice to the customer's phone."""
        return self._run(self._pay(invoice_id, provider, phone_number, notes, options))


class AsyncInvoicesService(_InvoiceCalls, AsyncService):
    async def create(
        self,
        params: CreateInvoiceParams | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Invoice:
        return await self._run(self._create(params, fields, options))

    async def retrieve(self, invoice_id: str, *, options: RequestOptionsInput = None) -> Invoice:
        return await self._run(self._retrieve(invoice_id, options))

    async def list(
        self,
        filters: InvoiceListFilters | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> AsyncCollection[Invoice]:
        return await self._list(self._list_call(filters, fields, options))

    async def update(
        self,
        invoice_id: str,
        params: UpdateInvoiceParams | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Invoice:
        return await self._run(self._update(invoice_id, params, fields, options))

    async def update_status(
        self, invoice_id: str, status: InvoiceStatus | str, *, options: RequestOptionsInput = None
    ) -> Invoice:
        return await self._run(self._update_status(invoice_id, status, options))

    async def list_payments(
        self, invoice_id: str, *, options: RequestOptionsInput = None
    ) -> AsyncCollection[PaymentTransaction]:
        return await self._list(self._list_payments(invoice_id, options))

    async def retrieve_payment(
        self, invoice_id: str, transaction_id: str, *, options: RequestOptionsInput = None
    ) -> PaymentTransaction:
        return await self._run(self._retrieve_payment(invoice_id, transaction_id, options))

    async def retrieve_public(self, invoice_id: str, *, options: RequestOptionsInput = None) -> Invoice:
        return await self._run(self._retrieve_public(invoice_id, options))

    async def pay(
        self,
        invoice_id: str,
        *,
        provider: Provider | str,
        phone_number: str,
        notes: str | None = None,
        options: RequestOptionsInput = None,
    ) -> PaymentInitiation:
        return await self._run(self._pay(invoice_id, provider, phone_number, notes, options))
