"""Facade: ``MullaClient`` is the single entry point. Services are created lazily on first use."""

from __future__ import annotations

from collections.abc import Awaitable, Mapping, Sequence
from functools import cached_property
from types import TracebackType
from typing import Any, Callable

from ._config import MullaConfig, reject_unknown_options
from ._http.middleware import LoggerLike
from ._http.requestor import ApiRequestor, AsyncApiRequestor
from ._http.retry import RetryStrategy
from .enums import Language
from .environment import Environment, EnvironmentResolver
from .errors import InvalidArgumentError
from .services import (
    AsyncChargesService,
    AsyncCheckoutService,
    AsyncCustomersService,
    AsyncInvoicesService,
    AsyncPayoutsService,
    AsyncRechargesService,
    AsyncReferenceDataService,
    AsyncWebhookEndpointService,
    ChargesService,
    CheckoutService,
    CustomersService,
    InvoicesService,
    PayoutsService,
    RechargesService,
    ReferenceDataService,
    WebhookEndpointService,
)
from .webhooks import Webhook


class _ClientBase:
    config: MullaConfig

    def _configure(self, api_key: str | None, options: dict[str, Any], unknown: Mapping[str, Any]) -> None:
        reject_unknown_options(unknown)
        if isinstance(api_key, Mapping):
            raise InvalidArgumentError(
                "Pass options as keyword arguments: MullaClient(api_key, base_url=...), or MullaClient(**options)."
            )
        self.config = MullaConfig.create(api_key, **options)

    @property
    def environment(self) -> Environment:
        return self.config.environment

    @property
    def is_live(self) -> bool:
        return self.config.environment.is_live

    @property
    def base_url(self) -> str:
        return self.config.base_url

    @property
    def masked_api_key(self) -> str:
        return self.config.masked_api_key

    def webhooks(self, secret: str | None = None, *, tolerance_seconds: int = 300) -> Webhook:
        """A webhook verifier. Uses ``webhook_secret`` from the client options when ``secret`` is omitted."""
        resolved = secret or self.config.webhook_secret
        if not resolved:
            raise InvalidArgumentError(
                'No webhook secret: pass client.webhooks(secret) or set the "webhook_secret" option.'
            )
        return Webhook(resolved, tolerance_seconds)

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(api_key={self.masked_api_key!r}, environment={self.environment.value!r}, "
            f"base_url={self.base_url!r})"
        )


class MullaClient(_ClientBase):
    """Synchronous client.

    ::

        from mulla import MullaClient

        mulla = MullaClient("sk_test_...")
        charge = mulla.charges.initiate(provider="MTN_RW", amount=1500, phone_number="0788123456")

    The SDK never reads environment variables: pass ``os.environ["MULLA_SECRET_KEY"]`` yourself.
    """

    def __init__(
        self,
        api_key: str | None = None,
        *,
        environment: Environment | str | None = None,
        base_url: str | None = None,
        webhook_secret: str | None = None,
        webhook_url: str | None = None,
        timeout: float | None = None,
        connect_timeout: float | None = None,
        max_retries: int | None = None,
        lang: Language | str | None = None,
        device_id: str | None = None,
        app_info: Mapping[str, str] | None = None,
        logger: LoggerLike | None = None,
        middleware: Sequence[object] | None = None,
        transport: Any = None,
        retry_strategy: RetryStrategy | None = None,
        environment_resolver: EnvironmentResolver | None = None,
        sleep: Callable[[float], Any] | None = None,
        **unknown: Any,
    ) -> None:
        options = {k: v for k, v in locals().items() if k not in ("self", "api_key", "unknown", "__class__")}
        self._configure(api_key, options, unknown)
        self._requestor = ApiRequestor(self.config)

    @cached_property
    def charges(self) -> ChargesService:
        return ChargesService(self._requestor, self.config)

    @cached_property
    def checkout(self) -> CheckoutService:
        return CheckoutService(self._requestor, self.config)

    @cached_property
    def payouts(self) -> PayoutsService:
        return PayoutsService(self._requestor, self.config)

    @cached_property
    def recharges(self) -> RechargesService:
        return RechargesService(self._requestor, self.config)

    @cached_property
    def invoices(self) -> InvoicesService:
        return InvoicesService(self._requestor, self.config)

    @cached_property
    def customers(self) -> CustomersService:
        return CustomersService(self._requestor, self.config)

    @cached_property
    def webhook_endpoint(self) -> WebhookEndpointService:
        return WebhookEndpointService(self._requestor, self.config)

    @cached_property
    def reference_data(self) -> ReferenceDataService:
        return ReferenceDataService(self._requestor, self.config)

    def close(self) -> None:
        """Closes the HTTP connection pool (only the one the SDK created)."""
        self._requestor.close()

    def __enter__(self) -> MullaClient:
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()


class AsyncMullaClient(_ClientBase):
    """Asynchronous client with the same API; every call is awaited.

    ::

        async with AsyncMullaClient("sk_test_...") as mulla:
            charge = await mulla.charges.initiate(provider="MTN_RW", amount=1500, phone_number="0788123456")
            async for invoice in await mulla.invoices.list():
                ...
    """

    def __init__(
        self,
        api_key: str | None = None,
        *,
        environment: Environment | str | None = None,
        base_url: str | None = None,
        webhook_secret: str | None = None,
        webhook_url: str | None = None,
        timeout: float | None = None,
        connect_timeout: float | None = None,
        max_retries: int | None = None,
        lang: Language | str | None = None,
        device_id: str | None = None,
        app_info: Mapping[str, str] | None = None,
        logger: LoggerLike | None = None,
        middleware: Sequence[object] | None = None,
        transport: Any = None,
        retry_strategy: RetryStrategy | None = None,
        environment_resolver: EnvironmentResolver | None = None,
        sleep: Callable[[float], Any | Awaitable[Any]] | None = None,
        **unknown: Any,
    ) -> None:
        options = {k: v for k, v in locals().items() if k not in ("self", "api_key", "unknown", "__class__")}
        self._configure(api_key, options, unknown)
        self._requestor = AsyncApiRequestor(self.config)

    @cached_property
    def charges(self) -> AsyncChargesService:
        return AsyncChargesService(self._requestor, self.config)

    @cached_property
    def checkout(self) -> AsyncCheckoutService:
        return AsyncCheckoutService(self._requestor, self.config)

    @cached_property
    def payouts(self) -> AsyncPayoutsService:
        return AsyncPayoutsService(self._requestor, self.config)

    @cached_property
    def recharges(self) -> AsyncRechargesService:
        return AsyncRechargesService(self._requestor, self.config)

    @cached_property
    def invoices(self) -> AsyncInvoicesService:
        return AsyncInvoicesService(self._requestor, self.config)

    @cached_property
    def customers(self) -> AsyncCustomersService:
        return AsyncCustomersService(self._requestor, self.config)

    @cached_property
    def webhook_endpoint(self) -> AsyncWebhookEndpointService:
        return AsyncWebhookEndpointService(self._requestor, self.config)

    @cached_property
    def reference_data(self) -> AsyncReferenceDataService:
        return AsyncReferenceDataService(self._requestor, self.config)

    async def aclose(self) -> None:
        await self._requestor.aclose()

    async def __aenter__(self) -> AsyncMullaClient:
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        await self.aclose()
