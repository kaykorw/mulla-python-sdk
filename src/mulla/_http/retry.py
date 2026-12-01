from __future__ import annotations

import random
from typing import Protocol, runtime_checkable

from ..errors import APIConnectionError, InvalidArgumentError
from .request import Request
from .response import Response

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
RETRYABLE_SAFE_STATUSES = frozenset({408, 429, 500, 502, 503, 504})
RETRYABLE_WRITE_STATUSES = frozenset({429, 503})


@runtime_checkable
class RetryStrategy(Protocol):
    """Strategy: decides whether a failed attempt is retried, and how long to wait first."""

    def should_retry(
        self,
        request: Request,
        response: Response | None,
        error: APIConnectionError | None,
        attempt: int,
    ) -> bool: ...

    def delay(self, attempt: int, response: Response | None) -> float: ...


def _retry_after(response: Response | None) -> float | None:
    value = response.header("retry-after") if response is not None else None
    if value is None:
        return None
    try:
        seconds = float(value.strip())
    except ValueError:
        return None
    return seconds if seconds >= 0 else None


class ExponentialBackoff:
    """Default retry rules, identical in every Mulla SDK.

    - Reads (GET/HEAD/OPTIONS): retried on connection errors and 408, 429, 500, 502, 503, 504.
    - Writes: retried on 429 and 503, or a connection error that certainly never reached Mulla.
      Writes keep their idempotency key across retries, so they can never charge twice.
    - Wait: the ``Retry-After`` header if numeric, else ``min(max_delay, base_delay * 2**(attempt-1))``
      with 50-100 % jitter. A ``Retry-After`` longer than ``max_delay`` is not retried.
    """

    def __init__(
        self,
        max_retries: int = 2,
        *,
        base_delay: float = 0.5,
        max_delay: float = 8.0,
        jitter: bool = True,
    ) -> None:
        if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
            raise InvalidArgumentError('The "max_retries" option must be an integer >= 0.')
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.jitter = jitter

    def should_retry(
        self,
        request: Request,
        response: Response | None,
        error: APIConnectionError | None,
        attempt: int,
    ) -> bool:
        if attempt > self.max_retries:
            return False
        safe = request.method in SAFE_METHODS
        if error is not None:
            return safe or not error.request_may_have_been_sent
        if response is None:
            return False
        statuses = RETRYABLE_SAFE_STATUSES if safe else RETRYABLE_WRITE_STATUSES
        if response.status_code not in statuses:
            return False
        retry_after = _retry_after(response)
        return not (retry_after is not None and retry_after > self.max_delay)

    def delay(self, attempt: int, response: Response | None) -> float:
        retry_after = _retry_after(response)
        if retry_after is not None:
            return retry_after
        delay = min(self.max_delay, self.base_delay * (2 ** (attempt - 1)))
        if self.jitter:
            delay *= 0.5 + random.random() * 0.5
        return float(delay)
