"""Chain of Responsibility: every request passes through a pipeline of middleware.

Order (outermost first): ClientContext -> Auth -> Idempotency -> Retry -> your middleware -> Logging
-> transport. Idempotency sits outside Retry, so every retry of a write reuses the same key.

Your own middleware is either an object with ``handle(request, next)`` (and ``handle_async`` for the
async client) or a plain function ``(request, next) -> Response`` (``async def`` for the async client).
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import time
from collections.abc import Awaitable, Sequence
from typing import Any, Callable, Protocol, Union, cast, runtime_checkable

from .._support.normalize import redact_url
from .._support.uuid import uuid_v4
from ..errors import APIConnectionError, InvalidArgumentError
from .request import Request
from .response import Response
from .retry import RetryStrategy

Handler = Callable[[Request], Response]
AsyncHandler = Callable[[Request], Awaitable[Response]]


@runtime_checkable
class Middleware(Protocol):
    def handle(self, request: Request, next: Handler) -> Response: ...


@runtime_checkable
class AsyncMiddleware(Protocol):
    async def handle_async(self, request: Request, next: AsyncHandler) -> Response: ...


MiddlewareLike = Union[Middleware, AsyncMiddleware, Callable[..., Any]]


class _BaseMiddleware:
    """Built-in middleware only change the request; one ``prepare`` serves sync and async."""

    def prepare(self, request: Request) -> Request:
        return request

    def handle(self, request: Request, next: Handler) -> Response:
        return next(self.prepare(request))

    async def handle_async(self, request: Request, next: AsyncHandler) -> Response:
        return await next(self.prepare(request))


class ClientContextMiddleware(_BaseMiddleware):
    """Adds the SDK identification headers, unless the caller already set them."""

    def __init__(self, *, user_agent: str, platform: str, device_id: str, lang: str | None = None) -> None:
        self._defaults = {
            "accept": "application/json",
            "user-agent": user_agent,
            "x-platform": platform,
            "x-device-id": device_id,
        }
        if lang:
            self._defaults["x-lang"] = lang
            self._defaults["accept-language"] = lang

    def prepare(self, request: Request) -> Request:
        for name, value in self._defaults.items():
            if not request.has_header(name):
                request = request.with_header(name, value)
        if request.body is not None and not request.has_header("content-type"):
            request = request.with_header("content-type", "application/json")
        return request


class AuthMiddleware(_BaseMiddleware):
    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def prepare(self, request: Request) -> Request:
        return request.with_header("x-api-key", self._api_key)

    def __repr__(self) -> str:
        return "AuthMiddleware(api_key='****')"


class IdempotencyMiddleware(_BaseMiddleware):
    """Gives every POST an ``x-idempotency-key`` (UUID v4) when the caller did not pass one."""

    def prepare(self, request: Request) -> Request:
        if request.method == "POST" and not request.has_header("x-idempotency-key"):
            return request.with_header("x-idempotency-key", uuid_v4())
        return request


class RetryMiddleware:
    def __init__(
        self,
        strategy: RetryStrategy,
        sleep: Callable[[float], None] = time.sleep,
        async_sleep: Callable[[float], Awaitable[None]] | None = None,
    ) -> None:
        self._strategy = strategy
        self._sleep = sleep
        self._async_sleep = async_sleep

    def handle(self, request: Request, next: Handler) -> Response:
        attempt = 1
        while True:
            current = request.with_attribute("attempt", attempt)
            try:
                response = next(current)
            except APIConnectionError as error:
                if not self._strategy.should_retry(current, None, error, attempt):
                    raise
                self._sleep(self._strategy.delay(attempt, None))
                attempt += 1
                continue
            if not self._strategy.should_retry(current, response, None, attempt):
                return response
            self._sleep(self._strategy.delay(attempt, response))
            attempt += 1

    async def handle_async(self, request: Request, next: AsyncHandler) -> Response:
        attempt = 1
        while True:
            current = request.with_attribute("attempt", attempt)
            try:
                response = await next(current)
            except APIConnectionError as error:
                if not self._strategy.should_retry(current, None, error, attempt):
                    raise
                await self._wait(self._strategy.delay(attempt, None))
                attempt += 1
                continue
            if not self._strategy.should_retry(current, response, None, attempt):
                return response
            await self._wait(self._strategy.delay(attempt, response))
            attempt += 1

    async def _wait(self, seconds: float) -> None:
        if self._async_sleep is not None:
            await self._async_sleep(seconds)
        else:
            await asyncio.sleep(seconds)


LoggerLike = Union[logging.Logger, logging.LoggerAdapter, Callable[[str, str, dict[str, Any]], None]]  # type: ignore[type-arg]


def _emit(logger: LoggerLike, level: str, message: str, context: dict[str, Any]) -> None:
    try:
        if isinstance(logger, (logging.Logger, logging.LoggerAdapter)):
            logger.log(logging.getLevelName(level.upper()), message, extra={"mulla": context})
        else:
            logger(level, message, context)
    except Exception:  # a broken logger must never break a payment
        pass


class LoggingMiddleware:
    """Logs one line per attempt. Never logs the API key or bodies; checkout tokens are redacted."""

    def __init__(self, logger: LoggerLike) -> None:
        self._logger = logger

    def _context(self, request: Request, started: float) -> dict[str, Any]:
        return {
            "method": request.method,
            "url": redact_url(request.url),
            "attempt": request.attributes.get("attempt", 1),
            "idempotency_key": request.header("x-idempotency-key"),
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        }

    def _log_response(self, request: Request, response: Response, started: float) -> None:
        context = {**self._context(request, started), "status": response.status_code}
        level = "debug" if response.is_success else ("error" if response.status_code >= 500 else "warning")
        _emit(
            self._logger, level, f"Mulla {request.method} {context['url']} -> {response.status_code}", context
        )

    def _log_error(self, request: Request, error: APIConnectionError, started: float) -> None:
        _emit(self._logger, "warning", f"Mulla request failed: {error}", self._context(request, started))

    def handle(self, request: Request, next: Handler) -> Response:
        started = time.perf_counter()
        try:
            response = next(request)
        except APIConnectionError as error:
            self._log_error(request, error, started)
            raise
        self._log_response(request, response, started)
        return response

    async def handle_async(self, request: Request, next: AsyncHandler) -> Response:
        started = time.perf_counter()
        try:
            response = await next(request)
        except APIConnectionError as error:
            self._log_error(request, error, started)
            raise
        self._log_response(request, response, started)
        return response


def _check_response(result: object) -> Response:
    if not isinstance(result, Response):
        raise InvalidArgumentError(
            f"Mulla middleware must return a Response (got {type(result).__name__}). Return next(request)."
        )
    return result


def build_pipeline(layers: Sequence[object], terminal: Handler) -> Handler:
    handler = terminal
    for layer in reversed(layers):
        handler = _wrap(layer, handler)
    return handler


def _wrap(layer: object, next_handler: Handler) -> Handler:
    if isinstance(layer, Middleware):
        method = layer.handle
        return lambda request: _check_response(method(request, next_handler))
    if callable(layer):
        fn = cast(Callable[[Request, Handler], Any], layer)
        return lambda request: _check_response(fn(request, next_handler))
    raise InvalidArgumentError("Mulla middleware must have handle(request, next) or be a callable.")


def build_async_pipeline(layers: Sequence[object], terminal: AsyncHandler) -> AsyncHandler:
    handler = terminal
    for layer in reversed(layers):
        handler = _wrap_async(layer, handler)
    return handler


def _wrap_async(layer: object, next_handler: AsyncHandler) -> AsyncHandler:
    if isinstance(layer, AsyncMiddleware):
        method = layer.handle_async

        async def run_method(request: Request) -> Response:
            return _check_response(await method(request, next_handler))

        return run_method
    if isinstance(layer, Middleware):
        raise InvalidArgumentError(
            f"{type(layer).__name__} has no handle_async(request, next), so it cannot run in AsyncMullaClient."
        )
    if callable(layer):
        fn = cast(Callable[[Request, AsyncHandler], Any], layer)

        async def run_callable(request: Request) -> Response:
            result = fn(request, next_handler)
            if inspect.isawaitable(result):
                result = await result
            return _check_response(result)

        return run_callable
    raise InvalidArgumentError("Mulla middleware must have handle_async(request, next) or be a callable.")
