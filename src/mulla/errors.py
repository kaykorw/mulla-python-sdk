"""Exceptions raised by the SDK.

Everything derives from :class:`MullaError`. API errors derive from :class:`ApiError` and are
specific per status code, so you can ``except NotFoundError`` instead of checking codes::

    MullaError
    ├── InvalidArgumentError         bad SDK input, raised before any request
    ├── SignatureVerificationError   webhook signature or payload is invalid
    ├── APIConnectionError           network failure, timeout (request_may_have_been_sent tells you if it was sent)
    └── ApiError                     the API answered with an error status
        ├── InvalidRequestError      400
        ├── AuthenticationError      401
        ├── PermissionDeniedError    403 (required_scope for API_KEY_SCOPE_DENIED)
        ├── NotFoundError            404
        ├── ConflictError            409
        │   └── IdempotencyError     409 with an IDEMPOTENCY_KEY_* error code
        ├── RateLimitError           429 (retry_after)
        └── ApiServerError           5xx
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ._http.response import Response

__all__ = [
    "HINTS",
    "APIConnectionError",
    "ApiError",
    "ApiServerError",
    "AuthenticationError",
    "ConflictError",
    "IdempotencyError",
    "InvalidArgumentError",
    "InvalidRequestError",
    "MullaError",
    "NotFoundError",
    "PermissionDeniedError",
    "RateLimitError",
    "SignatureVerificationError",
    "error_from_response",
]

HINTS: dict[str, str] = {
    "API_KEY_INVALID": "Check that you are using a secret key (sk_...) that is active and not expired.",
    "API_KEY_ENVIRONMENT_MISMATCH": (
        "Test keys (sk_test_) only work on the sandbox server and live keys (sk_live_) only on production. "
        "Check your key and base_url."
    ),
    "API_KEY_SCOPE_DENIED": (
        "This API key is missing the scope required by this endpoint. Add it in the Mulla dashboard."
    ),
    "API_KEY_IP_DENIED": "This server's IP address is not in the key's allowed IP list.",
    "MERCHANT_PENDING_REVIEW": "Your merchant account is still under review by Mulla.",
    "IDEMPOTENCY_KEY_CONFLICT": (
        "This idempotency key was already used. Fetch the existing resource instead of re-sending the request."
    ),
    "VALIDATION_FAILED": "One or more parameters are invalid. Unknown fields are rejected too.",
}


class MullaError(Exception):
    """Base class for every error the SDK raises."""

    @property
    def message(self) -> str:
        return str(self.args[0]) if self.args else ""


class InvalidArgumentError(MullaError, ValueError):
    """Invalid SDK input (bad option, missing parameter, malformed key). Raised before any request."""


class SignatureVerificationError(MullaError):
    """The webhook signature, timestamp or payload is invalid. Respond with HTTP 400."""


class APIConnectionError(MullaError):
    """The request failed before a response arrived (DNS, TLS, refused connection, timeout).

    ``request_may_have_been_sent`` is ``False`` when the SDK knows the request never reached Mulla,
    so it is always safe to retry. When ``True``, retry writes with the same idempotency key.
    """

    def __init__(self, message: str, *, request_may_have_been_sent: bool = True) -> None:
        super().__init__(message)
        self.request_may_have_been_sent = request_may_have_been_sent


class ApiError(MullaError):
    """The API answered with an error status.

    ``str(error)`` is the server's message as sent. ``hint`` says how to fix it when the SDK knows.
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        error_code: str | None = None,
        body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        raw_body: str | None = None,
        hint: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.body = body
        self.headers = headers or {}
        self.raw_body = raw_body
        self.hint = hint if hint is not None else (HINTS.get(error_code) if error_code else None)

    def __str__(self) -> str:
        prefix = f"[{self.error_code}] " if self.error_code else ""
        suffix = f" ({self.hint})" if self.hint else ""
        return f"{prefix}{self.message}{suffix}"

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(status_code={self.status_code}, error_code={self.error_code!r}, "
            f"message={self.message!r})"
        )


class InvalidRequestError(ApiError):
    """400: a parameter is missing or invalid (``VALIDATION_FAILED``)."""


class AuthenticationError(ApiError):
    """401: the API key is missing, invalid, expired or for the other environment."""


class PermissionDeniedError(ApiError):
    """403: the key lacks a scope, the IP is not allowed, or the merchant is under review."""

    def __init__(self, message: str, *, required_scope: str | None = None, **kwargs: Any) -> None:
        super().__init__(message, **kwargs)
        self.required_scope = required_scope


class NotFoundError(ApiError):
    """404: the resource does not exist, or belongs to another merchant or environment."""


class ConflictError(ApiError):
    """409: the request conflicts with the resource's current state."""


class IdempotencyError(ConflictError):
    """409: the idempotency key was already used with a different request."""


class RateLimitError(ApiError):
    """429: too many requests. ``retry_after`` is the wait in seconds when the server says."""

    def __init__(self, message: str, *, retry_after: int | None = None, **kwargs: Any) -> None:
        super().__init__(message, **kwargs)
        self.retry_after = retry_after


class ApiServerError(ApiError):
    """5xx: a server-side error. Safe to retry reads; retry writes with the same idempotency key."""


def _is_numeric(value: object) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return True
    if isinstance(value, str) and value.strip():
        try:
            float(value)
        except ValueError:
            return False
        return True
    return False


def _required_scope(body: dict[str, Any] | None) -> str | None:
    if not body:
        return None
    for key in ("requiredScope", "required_scope"):
        value = body.get(key)
        if isinstance(value, str) and value:
            return value
    missing = body.get("missing")
    if isinstance(missing, list) and missing:
        return ", ".join(str(item) for item in missing)
    return None


def error_from_response(response: Response) -> ApiError:
    """Factory: turns an error response into the most specific :class:`ApiError` subclass."""
    status = response.status_code
    decoded = response.json_or_none()
    body: dict[str, Any] | None = decoded if isinstance(decoded, dict) else None
    error_code = body.get("errorCode") if body else None
    if not isinstance(error_code, str):
        error_code = None

    server_message: Any = body.get("message") if body else None
    if isinstance(server_message, list):
        server_message = "; ".join(str(item) for item in server_message)
    if not isinstance(server_message, str) or not server_message:
        server_message = f"Mulla API request failed with HTTP {status}"

    kwargs: dict[str, Any] = {
        "status_code": status,
        "error_code": error_code,
        "body": body,
        "headers": dict(response.headers),
        "raw_body": response.text,
    }
    if status == 400:
        return InvalidRequestError(server_message, **kwargs)
    if status == 401:
        return AuthenticationError(server_message, **kwargs)
    if status == 403:
        return PermissionDeniedError(server_message, required_scope=_required_scope(body), **kwargs)
    if status == 404:
        return NotFoundError(server_message, **kwargs)
    if status == 409 and error_code is not None and error_code.startswith("IDEMPOTENCY_KEY"):
        return IdempotencyError(server_message, **kwargs)
    if status == 409:
        return ConflictError(server_message, **kwargs)
    if status == 429:
        retry_after: int | None = None
        header = response.header("retry-after")
        if header is not None and _is_numeric(header):
            retry_after = int(float(header))
        elif body is not None and _is_numeric(body.get("retryAfter")):
            retry_after = int(float(body["retryAfter"]))
        return RateLimitError(server_message, retry_after=retry_after, **kwargs)
    if status >= 500:
        return ApiServerError(server_message, **kwargs)
    return ApiError(server_message, **kwargs)
