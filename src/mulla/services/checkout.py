from __future__ import annotations

from typing import Any, ClassVar

from .._http.request_options import RequestOptionsInput
from .._support.normalize import path_id, query_string
from ..enums import ApiScope, Provider
from ..errors import InvalidArgumentError
from ..models import CheckoutSession
from ..params import normalize_phone_number
from ._base import AsyncService, Call, SyncService, model_parser


def _token(token: str) -> str:
    if not isinstance(token, str) or not token.strip():
        raise InvalidArgumentError("The checkout session token cannot be empty.")
    return token


class _CheckoutCalls:
    """Public checkout endpoints, authorised by the session token rather than a scope."""

    SCOPE: ClassVar[ApiScope | None] = None

    @staticmethod
    def _retrieve(session_id: str, token: str, options: RequestOptionsInput) -> Call[CheckoutSession]:
        return Call(
            "GET",
            f"checkout/{path_id(session_id, 'checkout session id')}",
            model_parser(CheckoutSession),
            query={"token": _token(token)},
            options=options,
        )

    @staticmethod
    def _pay(
        session_id: str, token: str, provider: Provider | str, phone_number: str, options: RequestOptionsInput
    ) -> Call[CheckoutSession]:
        if not phone_number:
            raise InvalidArgumentError("Missing required field(s) for checkout.pay: phone_number.")
        if not provider:
            raise InvalidArgumentError("Missing required field(s) for checkout.pay: provider.")
        return Call(
            "POST",
            f"checkout/{path_id(session_id, 'checkout session id')}/pay",
            model_parser(CheckoutSession),
            query={"token": _token(token)},
            body={"provider": provider, "phone_number": normalize_phone_number(phone_number)},
            options=options,
        )

    def events_url(self, session_id: str, token: str) -> str:
        """Server-Sent Events URL that streams this session's status changes (for browsers/apps)."""
        config: Any = getattr(self, "_config")  # noqa: B009
        base: str = config.base_url
        path = f"checkout/{path_id(session_id, 'checkout session id')}/events"
        return f"{base}/{path}{query_string({'token': _token(token)})}"


class CheckoutService(_CheckoutCalls, SyncService):
    """Hosted checkout sessions, as seen by the paying customer (needs the session token)."""

    def retrieve(
        self, session_id: str, token: str, *, options: RequestOptionsInput = None
    ) -> CheckoutSession:
        return self._run(self._retrieve(session_id, token, options))

    def pay(
        self,
        session_id: str,
        token: str,
        *,
        provider: Provider | str,
        phone_number: str,
        options: RequestOptionsInput = None,
    ) -> CheckoutSession:
        return self._run(self._pay(session_id, token, provider, phone_number, options))


class AsyncCheckoutService(_CheckoutCalls, AsyncService):
    async def retrieve(
        self, session_id: str, token: str, *, options: RequestOptionsInput = None
    ) -> CheckoutSession:
        return await self._run(self._retrieve(session_id, token, options))

    async def pay(
        self,
        session_id: str,
        token: str,
        *,
        provider: Provider | str,
        phone_number: str,
        options: RequestOptionsInput = None,
    ) -> CheckoutSession:
        return await self._run(self._pay(session_id, token, provider, phone_number, options))
