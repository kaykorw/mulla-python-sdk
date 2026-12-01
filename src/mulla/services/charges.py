from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from .._http.request_options import RequestOptionsInput
from .._support.normalize import path_id
from ..enums import ApiScope
from ..models import AsyncCollection, Charge, CheckoutSession, Collection
from ..params import CreateCheckoutParams, InitiateChargeParams, ListFilters, prepare
from ._base import AsyncService, Call, ListCall, SyncService, merge, model_parser


class _ChargeCalls:
    SCOPE: ClassVar[ApiScope | None] = ApiScope.CHARGES

    @staticmethod
    def _initiate(
        params: Mapping[str, Any] | None, fields: Mapping[str, Any], options: RequestOptionsInput
    ) -> Call[Charge]:
        body = prepare(
            merge(params, fields), required=("provider", "amount", "phone_number"), label="charges.initiate"
        )
        return Call("POST", "charges/initiate", model_parser(Charge), body=body, options=options)

    @staticmethod
    def _create_checkout(
        params: Mapping[str, Any] | None, fields: Mapping[str, Any], options: RequestOptionsInput
    ) -> Call[CheckoutSession]:
        body = prepare(
            merge(params, fields),
            required=("amount", "success_url", "cancel_url"),
            label="charges.create_checkout",
        )
        return Call("POST", "charges/checkout", model_parser(CheckoutSession), body=body, options=options)

    @staticmethod
    def _retrieve(charge_id: str, options: RequestOptionsInput) -> Call[Charge]:
        return Call(
            "GET", f"charges/{path_id(charge_id, 'charge id')}", model_parser(Charge), options=options
        )

    @staticmethod
    def _list_call(
        filters: Mapping[str, Any] | None, fields: Mapping[str, Any], options: RequestOptionsInput
    ) -> ListCall[Charge]:
        return ListCall("charges", Charge, merge(filters, fields), options)


class ChargesService(_ChargeCalls, SyncService):
    """Collect money from a customer's mobile money wallet."""

    def initiate(
        self,
        params: InitiateChargeParams | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Charge:
        """Sends a payment prompt to the customer's phone. The charge starts ``PENDING``:
        wait for the ``charge.success`` webhook, or call :meth:`wait_for_final_status`."""
        return self._run(self._initiate(params, fields, options))

    def create_checkout(
        self,
        params: CreateCheckoutParams | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> CheckoutSession:
        """Creates a hosted checkout session. Redirect the customer to ``session.checkout_url``."""
        return self._run(self._create_checkout(params, fields, options))

    def retrieve(self, charge_id: str, *, options: RequestOptionsInput = None) -> Charge:
        return self._run(self._retrieve(charge_id, options))

    def list(
        self, filters: ListFilters | None = None, /, *, options: RequestOptionsInput = None, **fields: Any
    ) -> Collection[Charge]:
        return self._list(self._list_call(filters, fields, options))

    def wait_for_final_status(self, charge_id: str, *, timeout: float = 120, interval: float = 5) -> Charge:
        """Polls until the charge is final or ``timeout`` seconds pass; returns the last state either way."""
        return self._poll(lambda: self.retrieve(charge_id), timeout, interval)


class AsyncChargesService(_ChargeCalls, AsyncService):
    async def initiate(
        self,
        params: InitiateChargeParams | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Charge:
        return await self._run(self._initiate(params, fields, options))

    async def create_checkout(
        self,
        params: CreateCheckoutParams | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> CheckoutSession:
        return await self._run(self._create_checkout(params, fields, options))

    async def retrieve(self, charge_id: str, *, options: RequestOptionsInput = None) -> Charge:
        return await self._run(self._retrieve(charge_id, options))

    async def list(
        self, filters: ListFilters | None = None, /, *, options: RequestOptionsInput = None, **fields: Any
    ) -> AsyncCollection[Charge]:
        return await self._list(self._list_call(filters, fields, options))

    async def wait_for_final_status(
        self, charge_id: str, *, timeout: float = 120, interval: float = 5
    ) -> Charge:
        result: Charge = await self._poll(lambda: self.retrieve(charge_id), timeout, interval)
        return result
