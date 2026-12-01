"""Template Method: services describe each API call once as a ``Call``; the sync and async base
classes run it. Resource services are therefore thin, and sync/async behaviour can never drift.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, ClassVar, Generic, Protocol, TypeVar

from .._http.request_options import RequestOptionsInput
from ..enums import ApiScope
from ..errors import InvalidArgumentError
from ..models import AsyncCollection, BaseModel, Collection

if TYPE_CHECKING:
    from .._config import MullaConfig
    from .._http.requestor import ApiRequestor, AsyncApiRequestor

R = TypeVar("R")
M = TypeVar("M", bound=BaseModel)


class _Final(Protocol):
    def is_final(self) -> bool: ...


F = TypeVar("F", bound=_Final)


@dataclass(frozen=True)
class Call(Generic[R]):
    method: str
    path: str
    parse: Callable[[Any], R]
    query: Mapping[str, Any] | None = None
    body: Any = None
    options: RequestOptionsInput = None


@dataclass(frozen=True)
class ListCall(Generic[M]):
    path: str
    model: type[M]
    filters: dict[str, Any] = field(default_factory=dict)
    options: RequestOptionsInput = None
    paged: bool = True


def model_parser(model: type[M]) -> Callable[[Any], M]:
    def parse(data: Any) -> M:
        return model(data if isinstance(data, Mapping) else {})

    return parse


def merge(params: Mapping[str, Any] | None, fields: Mapping[str, Any]) -> dict[str, Any]:
    """Lets every method take a dict, keyword arguments, or both (keywords win)."""
    if params is not None and not isinstance(params, Mapping):
        raise InvalidArgumentError("Parameters must be a dict (or keyword arguments).")
    return {**(params or {}), **fields}


def check_polling(timeout: float, interval: float) -> None:
    if interval < 1 or timeout < 0:
        raise InvalidArgumentError("Polling interval must be >= 1 second and timeout >= 0.")


class _ServiceBase:
    SCOPE: ClassVar[ApiScope | None] = None

    def __init__(self, requestor: Any, config: MullaConfig) -> None:
        self._requestor = requestor
        self._config = config


class SyncService(_ServiceBase):
    _requestor: ApiRequestor

    def _run(self, call: Call[R]) -> R:
        data = self._requestor.request(
            call.method, call.path, query=call.query, body=call.body, options=call.options, scope=self.SCOPE
        )
        return call.parse(data)

    def _list(self, call: ListCall[M]) -> Collection[M]:
        data = self._requestor.request(
            "GET", call.path, query=call.filters, options=call.options, scope=self.SCOPE
        )

        def fetch(page: int) -> Collection[M]:
            return self._list(ListCall(call.path, call.model, {**call.filters, "page": page}, call.options))

        return Collection.from_response(call.model, data, fetch if call.paged else None)

    def _poll(self, fetch: Callable[[], F], timeout: float, interval: float) -> F:
        check_polling(timeout, interval)
        deadline = time.monotonic() + timeout
        while True:
            model = fetch()
            now = time.monotonic()
            if model.is_final() or now >= deadline:
                return model
            self._config.sleep(min(interval, max(1.0, deadline - now)))


class AsyncService(_ServiceBase):
    _requestor: AsyncApiRequestor

    async def _run(self, call: Call[R]) -> R:
        data = await self._requestor.request(
            call.method, call.path, query=call.query, body=call.body, options=call.options, scope=self.SCOPE
        )
        return call.parse(data)

    async def _list(self, call: ListCall[M]) -> AsyncCollection[M]:
        data = await self._requestor.request(
            "GET", call.path, query=call.filters, options=call.options, scope=self.SCOPE
        )

        async def fetch(page: int) -> AsyncCollection[M]:
            return await self._list(
                ListCall(call.path, call.model, {**call.filters, "page": page}, call.options)
            )

        return AsyncCollection.from_response(call.model, data, fetch if call.paged else None)

    async def _poll(self, fetch: Callable[[], Any], timeout: float, interval: float) -> Any:
        check_polling(timeout, interval)
        deadline = time.monotonic() + timeout
        while True:
            model = await fetch()
            now = time.monotonic()
            if model.is_final() or now >= deadline:
                return model
            await self._config.async_sleep(min(interval, max(1.0, deadline - now)))
