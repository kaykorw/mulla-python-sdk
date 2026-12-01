from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from .._http.request_options import RequestOptionsInput
from .._support.normalize import path_id
from ..enums import ApiScope
from ..models import AsyncCollection, Collection, Customer, MullaObject
from ..params import CustomerListFilters, CustomerParams, prepare
from ._base import AsyncService, Call, ListCall, SyncService, merge, model_parser


class _CustomerCalls:
    SCOPE: ClassVar[ApiScope | None] = ApiScope.CUSTOMERS

    @staticmethod
    def _create(
        params: Mapping[str, Any] | None, fields: Mapping[str, Any], options: RequestOptionsInput
    ) -> Call[Customer]:
        body = prepare(merge(params, fields), required=("full_name",), label="customers.create")
        return Call("POST", "customers", model_parser(Customer), body=body, options=options)

    @staticmethod
    def _retrieve(customer_id: str, options: RequestOptionsInput) -> Call[Customer]:
        return Call(
            "GET", f"customers/{path_id(customer_id, 'customer id')}", model_parser(Customer), options=options
        )

    @staticmethod
    def _list_call(
        filters: Mapping[str, Any] | None, fields: Mapping[str, Any], options: RequestOptionsInput
    ) -> ListCall[Customer]:
        return ListCall("customers", Customer, merge(filters, fields), options)

    @staticmethod
    def _update(
        customer_id: str,
        params: Mapping[str, Any] | None,
        fields: Mapping[str, Any],
        options: RequestOptionsInput,
    ) -> Call[Customer]:
        body = prepare(merge(params, fields), required=("full_name",), label="customers.update")
        return Call(
            "PATCH",
            f"customers/{path_id(customer_id, 'customer id')}",
            model_parser(Customer),
            body=body,
            options=options,
        )

    @staticmethod
    def _flag(customer_id: str, action: str, options: RequestOptionsInput) -> Call[MullaObject]:
        return Call(
            "PATCH",
            f"customers/{path_id(customer_id, 'customer id')}/{action}",
            model_parser(MullaObject),
            body={},
            options=options,
        )


class CustomersService(_CustomerCalls, SyncService):
    def create(
        self, params: CustomerParams | None = None, /, *, options: RequestOptionsInput = None, **fields: Any
    ) -> Customer:
        return self._run(self._create(params, fields, options))

    def retrieve(self, customer_id: str, *, options: RequestOptionsInput = None) -> Customer:
        return self._run(self._retrieve(customer_id, options))

    def list(
        self,
        filters: CustomerListFilters | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Collection[Customer]:
        return self._list(self._list_call(filters, fields, options))

    def update(
        self,
        customer_id: str,
        params: CustomerParams | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Customer:
        """Replaces the customer's details. ``full_name`` is required here too."""
        return self._run(self._update(customer_id, params, fields, options))

    def blacklist(self, customer_id: str, *, options: RequestOptionsInput = None) -> MullaObject:
        return self._run(self._flag(customer_id, "blacklist", options))

    def whitelist(self, customer_id: str, *, options: RequestOptionsInput = None) -> MullaObject:
        return self._run(self._flag(customer_id, "whitelist", options))


class AsyncCustomersService(_CustomerCalls, AsyncService):
    async def create(
        self, params: CustomerParams | None = None, /, *, options: RequestOptionsInput = None, **fields: Any
    ) -> Customer:
        return await self._run(self._create(params, fields, options))

    async def retrieve(self, customer_id: str, *, options: RequestOptionsInput = None) -> Customer:
        return await self._run(self._retrieve(customer_id, options))

    async def list(
        self,
        filters: CustomerListFilters | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> AsyncCollection[Customer]:
        return await self._list(self._list_call(filters, fields, options))

    async def update(
        self,
        customer_id: str,
        params: CustomerParams | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Customer:
        return await self._run(self._update(customer_id, params, fields, options))

    async def blacklist(self, customer_id: str, *, options: RequestOptionsInput = None) -> MullaObject:
        return await self._run(self._flag(customer_id, "blacklist", options))

    async def whitelist(self, customer_id: str, *, options: RequestOptionsInput = None) -> MullaObject:
        return await self._run(self._flag(customer_id, "whitelist", options))
