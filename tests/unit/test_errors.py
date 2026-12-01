from __future__ import annotations

import pytest

from mulla import (
    ApiError,
    ApiServerError,
    AuthenticationError,
    ConflictError,
    IdempotencyError,
    InvalidRequestError,
    MullaClient,
    MullaError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
    Response,
)
from mulla.errors import HINTS, error_from_response
from mulla.testing import FakeTransport


@pytest.mark.parametrize(
    ("status", "code", "cls"),
    [
        (400, "VALIDATION_FAILED", InvalidRequestError),
        (401, "API_KEY_INVALID", AuthenticationError),
        (403, "API_KEY_IP_DENIED", PermissionDeniedError),
        (404, "NOT_FOUND", NotFoundError),
        (409, "CONFLICT", ConflictError),
        (409, "IDEMPOTENCY_KEY_CONFLICT", IdempotencyError),
        (409, "IDEMPOTENCY_KEY_IN_USE", IdempotencyError),
        (429, "RATE_LIMITED", RateLimitError),
        (500, "INTERNAL", ApiServerError),
        (502, None, ApiServerError),
        (418, "TEAPOT", ApiError),
    ],
)
def test_status_maps_to_class(status: int, code: str | None, cls: type[ApiError]) -> None:
    body = {"statusCode": status, "message": "Nope"}
    if code:
        body["errorCode"] = code
    error = error_from_response(Response.from_json(body, status))
    assert type(error) is cls
    assert isinstance(error, MullaError)
    assert error.status_code == status
    assert error.error_code == code
    assert error.message == "Nope"
    assert error.body == body


def test_idempotency_is_a_conflict() -> None:
    assert issubclass(IdempotencyError, ConflictError)


def test_array_message_and_hint() -> None:
    error = error_from_response(
        Response.from_json(
            {
                "statusCode": 400,
                "message": ["amount must be positive", "phone_number invalid"],
                "errorCode": "VALIDATION_FAILED",
            },
            400,
        )
    )
    assert error.message == "amount must be positive; phone_number invalid"
    assert error.hint == HINTS["VALIDATION_FAILED"]
    assert str(error).startswith("[VALIDATION_FAILED] amount must be positive; phone_number invalid (")


def test_fallback_message_for_non_json() -> None:
    error = error_from_response(Response(502, {}, b"<html>bad gateway</html>"))
    assert error.message == "Mulla API request failed with HTTP 502"
    assert error.raw_body == "<html>bad gateway</html>"
    assert error.body is None


def test_rate_limit_retry_after_from_header_or_body() -> None:
    from_header = error_from_response(Response.from_json({"errorCode": "X"}, 429, {"retry-after": "12"}))
    assert isinstance(from_header, RateLimitError)
    assert from_header.retry_after == 12
    from_body = error_from_response(Response.from_json({"errorCode": "X", "retryAfter": 7}, 429))
    assert isinstance(from_body, RateLimitError)
    assert from_body.retry_after == 7


def test_scope_error_uses_body_scope() -> None:
    fake = FakeTransport().push_error(403, "API_KEY_SCOPE_DENIED", "Forbidden", {"requiredScope": "PAYOUTS"})
    client = MullaClient("sk_test_abc_123", transport=fake)
    with pytest.raises(PermissionDeniedError) as info:
        client.charges.retrieve("ch_1")
    assert info.value.required_scope == "PAYOUTS"
    assert "Required scope: PAYOUTS." in str(info.value)


def test_scope_error_from_missing_list() -> None:
    fake = FakeTransport().push_error(
        403, "API_KEY_SCOPE_DENIED", "Forbidden", {"missing": ["INVOICES", "CUSTOMERS"]}
    )
    client = MullaClient("sk_test_abc_123", transport=fake)
    with pytest.raises(PermissionDeniedError) as info:
        client.invoices.retrieve("inv_1")
    assert info.value.required_scope == "INVOICES, CUSTOMERS"


def test_scope_error_falls_back_to_service_scope() -> None:
    fake = FakeTransport().push_error(403, "API_KEY_SCOPE_DENIED", "Forbidden")
    client = MullaClient("sk_test_abc_123", transport=fake)
    with pytest.raises(PermissionDeniedError) as info:
        client.payouts.retrieve("po_1")
    assert info.value.required_scope == "PAYOUTS"
    assert info.value.hint is not None
    assert info.value.hint.endswith("Required scope: PAYOUTS.")


def test_other_403_has_no_scope() -> None:
    fake = FakeTransport().push_error(403, "MERCHANT_PENDING_REVIEW", "Under review")
    client = MullaClient("sk_test_abc_123", transport=fake)
    with pytest.raises(PermissionDeniedError) as info:
        client.charges.retrieve("ch_1")
    assert info.value.required_scope is None
    assert info.value.hint == HINTS["MERCHANT_PENDING_REVIEW"]


def test_repr_is_compact() -> None:
    error = error_from_response(Response.from_json({"message": "Nope", "errorCode": "X"}, 404))
    assert repr(error) == "NotFoundError(status_code=404, error_code='X', message='Nope')"
