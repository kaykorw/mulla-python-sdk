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
    @property
    def message(self) -> str:
        return str(self.args[0]) if self.args else ""


class InvalidArgumentError(MullaError, ValueError):
    pass


class SignatureVerificationError(MullaError):
    pass


class APIConnectionError(MullaError):
    """``request_may_have_been_sent`` is False when the request certainly never reached Mulla,
    so a retry can never create a duplicate."""

    def __init__(self, message: str, *, request_may_have_been_sent: bool = True) -> None:
        super().__init__(message)
        self.request_may_have_been_sent = request_may_have_been_sent


class ApiError(MullaError):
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
    pass


class AuthenticationError(ApiError):
    pass


class PermissionDeniedError(ApiError):
    def __init__(self, message: str, *, required_scope: str | None = None, **kwargs: Any) -> None:
        super().__init__(message, **kwargs)
        self.required_scope = required_scope


class NotFoundError(ApiError):
    pass


class ConflictError(ApiError):
    pass


class IdempotencyError(ConflictError):
    pass


class RateLimitError(ApiError):
    def __init__(self, message: str, *, retry_after: int | None = None, **kwargs: Any) -> None:
        super().__init__(message, **kwargs)
        self.retry_after = retry_after


class ApiServerError(ApiError):
    pass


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
