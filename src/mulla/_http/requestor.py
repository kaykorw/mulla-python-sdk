from __future__ import annotations

import inspect
import json
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, cast

from .._support.normalize import query_string, to_wire
from ..enums import ApiScope
from ..errors import ApiError, PermissionDeniedError, error_from_response
from .middleware import (
    AuthMiddleware,
    ClientContextMiddleware,
    IdempotencyMiddleware,
    LoggingMiddleware,
    RetryMiddleware,
    build_async_pipeline,
    build_pipeline,
)
from .request import Request
from .request_options import RequestOptions, RequestOptionsInput
from .response import Response
from .transport import AsyncHttpxTransport, AsyncTransport, HttpxTransport, Transport

if TYPE_CHECKING:
    from .._config import MullaConfig


class _BaseRequestor:
    def __init__(self, config: MullaConfig) -> None:
        self.config = config

    def _layers(self, retry: RetryMiddleware) -> list[object]:
        config = self.config
        layers: list[object] = [
            ClientContextMiddleware(
                user_agent=config.user_agent,
                platform=f"{_platform()}",
                device_id=config.device_id,
                lang=config.lang.value if config.lang else None,
            ),
            AuthMiddleware(config.api_key),
            IdempotencyMiddleware(),
            retry,
            *config.middleware,
        ]
        if config.logger is not None:
            layers.append(LoggingMiddleware(config.logger))
        return layers

    def build_request(
        self,
        method: str,
        path: str,
        *,
        query: Mapping[str, Any] | None = None,
        body: Any = None,
        options: RequestOptionsInput = None,
    ) -> Request:
        opts = RequestOptions.coerce(options)
        headers: dict[str, str] = {str(k).lower(): str(v) for k, v in opts.headers.items()}
        if opts.idempotency_key:
            headers["x-idempotency-key"] = opts.idempotency_key
        if opts.lang is not None:
            lang = opts.lang.value if hasattr(opts.lang, "value") else str(opts.lang)
            headers["x-lang"] = lang
            headers["accept-language"] = lang
        payload: bytes | None = None
        if body is not None:
            payload = json.dumps(to_wire(body), separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        url = f"{self.config.base_url}/{path.lstrip('/')}{query_string(query)}"
        return Request(method, url, headers, payload, opts.timeout)

    @staticmethod
    def handle_response(response: Response, scope: ApiScope | None) -> Any:
        if not response.is_success:
            error = error_from_response(response)
            if isinstance(error, PermissionDeniedError) and error.error_code == "API_KEY_SCOPE_DENIED":
                if error.required_scope is None and scope is not None:
                    error.required_scope = scope.value
                if error.required_scope:
                    error.hint = f"{error.hint or ''} Required scope: {error.required_scope}.".strip()
            raise error
        try:
            return response.json()
        except ValueError:
            raise ApiError(
                "Mulla returned a response that is not valid JSON.",
                status_code=response.status_code,
                headers=dict(response.headers),
                raw_body=response.text,
            ) from None


def _platform() -> str:
    from .._version import PLATFORM, VERSION

    return f"{PLATFORM}/{VERSION}"


class ApiRequestor(_BaseRequestor):
    """Sends requests through the middleware pipeline and turns error responses into exceptions."""

    def __init__(self, config: MullaConfig) -> None:
        super().__init__(config)
        transport = config.transport
        if transport is None:
            transport = HttpxTransport(timeout=config.timeout, connect_timeout=config.connect_timeout)
        elif not isinstance(transport, Transport) or inspect.iscoroutinefunction(transport.send):
            raise _bad_transport("send(request) -> Response (use AsyncMullaClient for an async transport)")
        self.transport: Transport = transport
        retry = RetryMiddleware(config.retry_strategy, sleep=_sync_sleep(config))
        self._handler = build_pipeline(self._layers(retry), self.transport.send)

    def send(self, request: Request) -> Response:
        return self._handler(request)

    def request(
        self,
        method: str,
        path: str,
        *,
        query: Mapping[str, Any] | None = None,
        body: Any = None,
        options: RequestOptionsInput = None,
        scope: ApiScope | None = None,
    ) -> Any:
        request = self.build_request(method, path, query=query, body=body, options=options)
        return self.handle_response(self.send(request), scope)

    def close(self) -> None:
        close = getattr(self.transport, "close", None)
        if callable(close):
            close()


class AsyncApiRequestor(_BaseRequestor):
    def __init__(self, config: MullaConfig) -> None:
        super().__init__(config)
        transport = config.transport
        if transport is None:
            transport = AsyncHttpxTransport(timeout=config.timeout, connect_timeout=config.connect_timeout)
        elif not isinstance(transport, AsyncTransport):
            raise _bad_transport("async send(request) -> Response")
        self.transport: AsyncTransport = transport
        retry = RetryMiddleware(config.retry_strategy, async_sleep=config.async_sleep)
        self._handler = build_async_pipeline(self._layers(retry), self._send_transport)

    async def _send_transport(self, request: Request) -> Response:
        # Accepts sync transports too (e.g. FakeTransport), so one test double serves both clients.
        result: Any = self.transport.send(request)
        if inspect.isawaitable(result):
            result = await result
        return cast(Response, result)

    async def send(self, request: Request) -> Response:
        return await self._handler(request)

    async def request(
        self,
        method: str,
        path: str,
        *,
        query: Mapping[str, Any] | None = None,
        body: Any = None,
        options: RequestOptionsInput = None,
        scope: ApiScope | None = None,
    ) -> Any:
        request = self.build_request(method, path, query=query, body=body, options=options)
        return self.handle_response(await self.send(request), scope)

    async def aclose(self) -> None:
        aclose = getattr(self.transport, "aclose", None)
        if callable(aclose):
            await aclose()


def _sync_sleep(config: MullaConfig) -> Any:
    return config.sleep


def _bad_transport(signature: str) -> Exception:
    from ..errors import InvalidArgumentError

    return InvalidArgumentError(f'The "transport" option must have {signature}.')
