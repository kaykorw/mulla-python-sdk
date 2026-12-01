from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Union

from .._support.uuid import is_valid_uuid
from ..enums import Language
from ..errors import InvalidArgumentError

_ALLOWED = ("idempotency_key", "lang", "timeout", "headers")


@dataclass(frozen=True)
class RequestOptions:
    """Per-request options. Every service method takes them as ``options=``.

    - ``idempotency_key``: your own UUID, so re-sending a payment can never charge twice.
    - ``lang``: language of the customer-facing messages (``en``, ``fr``, ``rw``, ``sw``).
    - ``timeout``: seconds, overrides the client's ``timeout``.
    - ``headers``: extra HTTP headers.
    """

    idempotency_key: str | None = None
    lang: Language | str | None = None
    timeout: float | None = None
    headers: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.idempotency_key is not None and not is_valid_uuid(self.idempotency_key):
            raise InvalidArgumentError(
                'The "idempotency_key" option must be a UUID, for example str(uuid.uuid4()).'
            )
        if self.lang is not None:
            lang = Language.try_from(self.lang)
            if lang is None:
                raise InvalidArgumentError('The "lang" option must be one of: en, fr, rw, sw.')
            object.__setattr__(self, "lang", lang)
        if self.timeout is not None and (
            isinstance(self.timeout, bool)
            or not isinstance(self.timeout, (int, float))
            or not math.isfinite(self.timeout)
            or self.timeout <= 0
        ):
            raise InvalidArgumentError('The "timeout" option must be a positive number of seconds.')

    @classmethod
    def coerce(cls, options: RequestOptionsInput) -> RequestOptions:
        if options is None:
            return cls()
        if isinstance(options, RequestOptions):
            return options
        if not isinstance(options, Mapping):
            raise InvalidArgumentError("Request options must be a RequestOptions or a dict.")
        unknown = [k for k in options if k not in _ALLOWED]
        if unknown:
            raise InvalidArgumentError(
                f"Unknown request option(s): {', '.join(map(str, unknown))}. Allowed: {', '.join(_ALLOWED)}."
            )
        return cls(**dict(options))


RequestOptionsInput = Union[RequestOptions, Mapping[str, Any], None]
