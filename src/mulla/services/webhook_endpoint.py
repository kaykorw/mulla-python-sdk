from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from .._http.request_options import RequestOptionsInput
from ..enums import ApiScope
from ..errors import InvalidArgumentError
from ..models import WebhookEndpoint, WebhookTestResult
from ._base import AsyncService, Call, SyncService, merge, model_parser


class _WebhookEndpointCalls:
    """Your account's single webhook endpoint (no scope needed)."""

    SCOPE: ClassVar[ApiScope | None] = None

    def _create(
        self, url: str | None, is_active: bool, options: RequestOptionsInput
    ) -> Call[WebhookEndpoint]:
        config: Any = getattr(self, "_config")  # noqa: B009
        target = url or config.webhook_url
        if not target:
            raise InvalidArgumentError(
                'Pass the webhook URL: webhook_endpoint.create("https://...") or set the "webhook_url" option.'
            )
        return Call(
            "POST",
            "webhooks",
            model_parser(WebhookEndpoint),
            body={"url": target, "is_active": is_active},
            options=options,
        )

    @staticmethod
    def _retrieve(options: RequestOptionsInput) -> Call[WebhookEndpoint]:
        return Call("GET", "webhooks", model_parser(WebhookEndpoint), options=options)

    @staticmethod
    def _update(
        changes: Mapping[str, Any] | None, fields: Mapping[str, Any], options: RequestOptionsInput
    ) -> Call[WebhookEndpoint]:
        body = merge(changes, fields)
        unknown = [k for k in body if k not in ("url", "is_active")]
        if unknown:
            raise InvalidArgumentError(
                f"webhook_endpoint.update only accepts url and is_active (got {', '.join(unknown)})."
            )
        if not body:
            raise InvalidArgumentError("webhook_endpoint.update needs url and/or is_active.")
        return Call("PATCH", "webhooks", model_parser(WebhookEndpoint), body=body, options=options)

    @staticmethod
    def _rotate_secret(options: RequestOptionsInput) -> Call[WebhookEndpoint]:
        return Call("POST", "webhooks/rotate-secret", model_parser(WebhookEndpoint), body={}, options=options)

    @staticmethod
    def _test(options: RequestOptionsInput) -> Call[WebhookTestResult]:
        return Call("POST", "webhooks/test", model_parser(WebhookTestResult), body={}, options=options)


class WebhookEndpointService(_WebhookEndpointCalls, SyncService):
    def create(
        self, url: str | None = None, *, is_active: bool = True, options: RequestOptionsInput = None
    ) -> WebhookEndpoint:
        """Registers your endpoint. Save ``endpoint.secret``: it is shown in full only now."""
        return self._run(self._create(url, is_active, options))

    def retrieve(self, *, options: RequestOptionsInput = None) -> WebhookEndpoint:
        return self._run(self._retrieve(options))

    def update(
        self,
        changes: Mapping[str, Any] | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> WebhookEndpoint:
        return self._run(self._update(changes, fields, options))

    def rotate_secret(self, *, options: RequestOptionsInput = None) -> WebhookEndpoint:
        """Issues a new signing secret (returned in full once). The old one stops working."""
        return self._run(self._rotate_secret(options))

    def test(self, *, options: RequestOptionsInput = None) -> WebhookTestResult:
        """Sends a signed ``webhook.test`` event to your endpoint and reports how it answered."""
        return self._run(self._test(options))


class AsyncWebhookEndpointService(_WebhookEndpointCalls, AsyncService):
    async def create(
        self, url: str | None = None, *, is_active: bool = True, options: RequestOptionsInput = None
    ) -> WebhookEndpoint:
        return await self._run(self._create(url, is_active, options))

    async def retrieve(self, *, options: RequestOptionsInput = None) -> WebhookEndpoint:
        return await self._run(self._retrieve(options))

    async def update(
        self,
        changes: Mapping[str, Any] | None = None,
        /,
        *,
        options: RequestOptionsInput = None,
        **fields: Any,
    ) -> WebhookEndpoint:
        return await self._run(self._update(changes, fields, options))

    async def rotate_secret(self, *, options: RequestOptionsInput = None) -> WebhookEndpoint:
        return await self._run(self._rotate_secret(options))

    async def test(self, *, options: RequestOptionsInput = None) -> WebhookTestResult:
        return await self._run(self._test(options))
