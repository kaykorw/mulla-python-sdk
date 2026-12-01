from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from .._http.request_options import RequestOptionsInput
from ..enums import ApiScope
from ..errors import InvalidArgumentError
from ..models import AsyncCollection, Collection, MullaObject
from ._base import AsyncService, ListCall, SyncService, merge


class _ReferenceCalls:
    SCOPE: ClassVar[ApiScope | None] = None

    @staticmethod
    def _banks(
        filters: Mapping[str, Any] | None, fields: Mapping[str, Any], options: RequestOptionsInput
    ) -> ListCall[MullaObject]:
        query = merge(filters, fields)
        if not query.get("country"):
            raise InvalidArgumentError(
                'reference_data.banks needs a "country" filter, for example country="RW".'
            )
        return ListCall("banks", MullaObject, query, options)

    @staticmethod
    def _bank_branches(
        filters: Mapping[str, Any] | None, fields: Mapping[str, Any], options: RequestOptionsInput
    ) -> ListCall[MullaObject]:
        query = merge(filters, fields)
        if not query.get("code") and not query.get("swift"):
            raise InvalidArgumentError('reference_data.bank_branches needs a "code" or "swift" filter.')
        return ListCall("banks/branches", MullaObject, query, options)

    @staticmethod
    def _simple(
        path: str, filters: Mapping[str, Any] | None, fields: Mapping[str, Any], options: RequestOptionsInput
    ) -> ListCall[MullaObject]:
        return ListCall(path, MullaObject, merge(filters, fields), options)


class ReferenceDataService(_ReferenceCalls, SyncService):
    """Banks, countries, currencies and API key scopes."""

    def banks(
        self,
        filters: Mapping[str, Any] | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Collection[MullaObject]:
        return self._list(self._banks(filters, fields, options))

    def bank_branches(
        self,
        filters: Mapping[str, Any] | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Collection[MullaObject]:
        return self._list(self._bank_branches(filters, fields, options))

    def countries(
        self,
        filters: Mapping[str, Any] | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Collection[MullaObject]:
        return self._list(self._simple("countries", filters, fields, options))

    def currencies(
        self,
        filters: Mapping[str, Any] | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Collection[MullaObject]:
        return self._list(self._simple("currencies", filters, fields, options))

    def scopes(
        self,
        filters: Mapping[str, Any] | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> Collection[MullaObject]:
        return self._list(self._simple("scopes", filters, fields, options))


class AsyncReferenceDataService(_ReferenceCalls, AsyncService):
    async def banks(
        self,
        filters: Mapping[str, Any] | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> AsyncCollection[MullaObject]:
        return await self._list(self._banks(filters, fields, options))

    async def bank_branches(
        self,
        filters: Mapping[str, Any] | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> AsyncCollection[MullaObject]:
        return await self._list(self._bank_branches(filters, fields, options))

    async def countries(
        self,
        filters: Mapping[str, Any] | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> AsyncCollection[MullaObject]:
        return await self._list(self._simple("countries", filters, fields, options))

    async def currencies(
        self,
        filters: Mapping[str, Any] | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> AsyncCollection[MullaObject]:
        return await self._list(self._simple("currencies", filters, fields, options))

    async def scopes(
        self,
        filters: Mapping[str, Any] | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> AsyncCollection[MullaObject]:
        return await self._list(self._simple("scopes", filters, fields, options))
