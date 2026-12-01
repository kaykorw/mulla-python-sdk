from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from .._http.request_options import RequestOptionsInput
from .._support.normalize import path_id
from ..enums import ApiScope
from ..models import AsyncCollection, Collection, Payout, Recharge
from ..params import CreatePayoutParams, InitiateRechargeParams, ListFilters, prepare
from ._base import AsyncService, Call, ListCall, SyncService, merge, model_parser


class _PayoutCalls:
    SCOPE: ClassVar[ApiScope | None] = ApiScope.PAYOUTS

    @staticmethod
    def _initiate(
        params: Mapping[str, Any] | None, fields: Mapping[str, Any], options: RequestOptionsInput
    ) -> Call[Payout]:
        body = prepare(
            merge(params, fields),
            required=("provider", "amount", "phone_number", "reason"),
            label="payouts.initiate",
        )
        return Call("POST", "payouts/initiate", model_parser(Payout), body=body, options=options)

    @staticmethod
    def _retrieve(payout_id: str, options: RequestOptionsInput) -> Call[Payout]:
        return Call(
            "GET", f"payouts/{path_id(payout_id, 'payout id')}", model_parser(Payout), options=options
        )

    @staticmethod
    def _list_call(
        filters: Mapping[str, Any] | None, fields: Mapping[str, Any], options: RequestOptionsInput
    ) -> ListCall[Payout]:
        return ListCall("payouts", Payout, merge(filters, fields), options)


class PayoutsService(_PayoutCalls, SyncService):
    """Send money from your Mulla balance to a mobile money wallet."""

    def initiate(
        self,
        params: CreatePayoutParams | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Payout:
        return self._run(self._initiate(params, fields, options))

    def retrieve(self, payout_id: str, *, options: RequestOptionsInput = None) -> Payout:
        return self._run(self._retrieve(payout_id, options))

    def list(
        self, filters: ListFilters | None = None, /, *, options: RequestOptionsInput = None, **fields: Any
    ) -> Collection[Payout]:
        return self._list(self._list_call(filters, fields, options))

    def wait_for_final_status(self, payout_id: str, *, timeout: float = 120, interval: float = 5) -> Payout:
        return self._poll(lambda: self.retrieve(payout_id), timeout, interval)


class AsyncPayoutsService(_PayoutCalls, AsyncService):
    async def initiate(
        self,
        params: CreatePayoutParams | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Payout:
        return await self._run(self._initiate(params, fields, options))

    async def retrieve(self, payout_id: str, *, options: RequestOptionsInput = None) -> Payout:
        return await self._run(self._retrieve(payout_id, options))

    async def list(
        self, filters: ListFilters | None = None, /, *, options: RequestOptionsInput = None, **fields: Any
    ) -> AsyncCollection[Payout]:
        return await self._list(self._list_call(filters, fields, options))

    async def wait_for_final_status(
        self, payout_id: str, *, timeout: float = 120, interval: float = 5
    ) -> Payout:
        result: Payout = await self._poll(lambda: self.retrieve(payout_id), timeout, interval)
        return result


class _RechargeCalls:
    SCOPE: ClassVar[ApiScope | None] = ApiScope.RECHARGES

    @staticmethod
    def _initiate(
        params: Mapping[str, Any] | None, fields: Mapping[str, Any], options: RequestOptionsInput
    ) -> Call[Recharge]:
        body = prepare(
            merge(params, fields), required=("provider", "amount", "phone_number"), label="recharges.initiate"
        )
        return Call("POST", "recharge/initiate", model_parser(Recharge), body=body, options=options)

    @staticmethod
    def _retrieve(recharge_id: str, options: RequestOptionsInput) -> Call[Recharge]:
        return Call(
            "GET", f"recharge/{path_id(recharge_id, 'recharge id')}", model_parser(Recharge), options=options
        )

    @staticmethod
    def _list_call(
        filters: Mapping[str, Any] | None, fields: Mapping[str, Any], options: RequestOptionsInput
    ) -> ListCall[Recharge]:
        return ListCall("recharge", Recharge, merge(filters, fields), options)


class RechargesService(_RechargeCalls, SyncService):
    """Top up your Mulla balance from a mobile money wallet."""

    def initiate(
        self,
        params: InitiateRechargeParams | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Recharge:
        return self._run(self._initiate(params, fields, options))

    def retrieve(self, recharge_id: str, *, options: RequestOptionsInput = None) -> Recharge:
        return self._run(self._retrieve(recharge_id, options))

    def list(
        self,
        filters: Mapping[str, Any] | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Collection[Recharge]:
        return self._list(self._list_call(filters, fields, options))

    def wait_for_final_status(
        self, recharge_id: str, *, timeout: float = 120, interval: float = 5
    ) -> Recharge:
        return self._poll(lambda: self.retrieve(recharge_id), timeout, interval)


class AsyncRechargesService(_RechargeCalls, AsyncService):
    async def initiate(
        self,
        params: InitiateRechargeParams | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Recharge:
        return await self._run(self._initiate(params, fields, options))

    async def retrieve(self, recharge_id: str, *, options: RequestOptionsInput = None) -> Recharge:
        return await self._run(self._retrieve(recharge_id, options))

    async def list(
        self,
        filters: Mapping[str, Any] | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> AsyncCollection[Recharge]:
        return await self._list(self._list_call(filters, fields, options))

    async def wait_for_final_status(
        self, recharge_id: str, *, timeout: float = 120, interval: float = 5
    ) -> Recharge:
        result: Recharge = await self._poll(lambda: self.retrieve(recharge_id), timeout, interval)
        return result
