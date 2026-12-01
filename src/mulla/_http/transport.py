"""Adapter: the SDK talks to a small ``Transport`` interface; httpx is plugged in behind it.

Implement ``Transport`` (or ``AsyncTransport``) yourself to use another HTTP client, or use
``mulla.testing.FakeTransport`` in tests.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

import httpx

from ..errors import APIConnectionError
from .request import Request
from .response import Response


@runtime_checkable
class Transport(Protocol):
    def send(self, request: Request) -> Response:
        """Sends the request. Raise ``APIConnectionError`` when no response arrives."""
        ...


@runtime_checkable
class AsyncTransport(Protocol):
    async def send(self, request: Request) -> Response: ...


def _connection_error(error: httpx.HTTPError) -> APIConnectionError:
    # ConnectError / ConnectTimeout happen before any byte of the request is written, so a retry
    # can never create a duplicate. Anything later (read timeout, dropped connection) may have reached Mulla.
    never_sent = isinstance(error, (httpx.ConnectError, httpx.ConnectTimeout, httpx.UnsupportedProtocol))
    detail = str(error) or type(error).__name__
    return APIConnectionError(
        f"Could not reach Mulla: {detail}",
        request_may_have_been_sent=not never_sent,
    )


def _timeout(request: Request, timeout: float, connect_timeout: float) -> httpx.Timeout:
    return httpx.Timeout(request.timeout or timeout, connect=connect_timeout)


def _to_response(response: httpx.Response) -> Response:
    return Response(response.status_code, dict(response.headers.items()), response.content)


class HttpxTransport:
    """Default sync transport. Redirects are never followed and TLS is always verified."""

    def __init__(
        self,
        *,
        timeout: float = 30.0,
        connect_timeout: float = 10.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._timeout = timeout
        self._connect_timeout = connect_timeout
        self._owns_client = client is None
        self._client_instance = client

    @property
    def _client(self) -> httpx.Client:
        # Created on first use: building an SSL context is slow, and many clients never send.
        if self._client_instance is None:
            self._client_instance = httpx.Client(follow_redirects=False, verify=True)
        return self._client_instance

    def send(self, request: Request) -> Response:
        try:
            response = self._client.request(
                request.method,
                request.url,
                headers=dict(request.headers),
                content=request.body,
                timeout=_timeout(request, self._timeout, self._connect_timeout),
                follow_redirects=False,
            )
        except httpx.HTTPError as error:
            raise _connection_error(error) from error
        return _to_response(response)

    def close(self) -> None:
        if self._owns_client and self._client_instance is not None:
            self._client_instance.close()
            self._client_instance = None


class AsyncHttpxTransport:
    """Default async transport, on ``httpx.AsyncClient``."""

    def __init__(
        self,
        *,
        timeout: float = 30.0,
        connect_timeout: float = 10.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._timeout = timeout
        self._connect_timeout = connect_timeout
        self._owns_client = client is None
        self._client_instance = client

    @property
    def _client(self) -> httpx.AsyncClient:
        # Created on first use: building an SSL context is slow, and many clients never send.
        if self._client_instance is None:
            self._client_instance = httpx.AsyncClient(follow_redirects=False, verify=True)
        return self._client_instance

    async def send(self, request: Request) -> Response:
        try:
            response = await self._client.request(
                request.method,
                request.url,
                headers=dict(request.headers),
                content=request.body,
                timeout=_timeout(request, self._timeout, self._connect_timeout),
                follow_redirects=False,
            )
        except httpx.HTTPError as error:
            raise _connection_error(error) from error
        return _to_response(response)

    async def aclose(self) -> None:
        if self._owns_client and self._client_instance is not None:
            await self._client_instance.aclose()
            self._client_instance = None
