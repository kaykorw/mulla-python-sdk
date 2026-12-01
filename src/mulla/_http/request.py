from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from ..errors import InvalidArgumentError

_TOKEN = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]+$")
_BAD_VALUE = re.compile(r"[\r\n\x00]")


def _check_header(name: str, value: str) -> None:
    if not _TOKEN.match(name):
        raise InvalidArgumentError(f'Invalid HTTP header name "{name}".')
    if _BAD_VALUE.search(value):
        raise InvalidArgumentError(f'The value of HTTP header "{name}" contains a line break or NUL byte.')


@dataclass(frozen=True)
class Request:
    """An outgoing HTTP request. Immutable: middleware returns changed copies.

    Header names are always lower-case.
    """

    method: str
    url: str
    headers: Mapping[str, str] = field(default_factory=dict)
    body: bytes | None = None
    timeout: float | None = None
    attributes: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        normalised: dict[str, str] = {}
        for name, value in self.headers.items():
            lower = str(name).lower()
            text = str(value)
            _check_header(lower, text)
            normalised[lower] = text
        object.__setattr__(self, "headers", normalised)
        object.__setattr__(self, "method", self.method.upper())

    def header(self, name: str) -> str | None:
        return self.headers.get(name.lower())

    def has_header(self, name: str) -> bool:
        return name.lower() in self.headers

    def with_header(self, name: str, value: str) -> Request:
        headers = dict(self.headers)
        headers[name.lower()] = value
        return replace(self, headers=headers)

    def with_attribute(self, name: str, value: Any) -> Request:
        attributes = dict(self.attributes)
        attributes[name] = value
        return replace(self, attributes=attributes)

    def json(self) -> Any:
        """The decoded JSON body, or ``None``."""
        if not self.body:
            return None
        return json.loads(self.body.decode("utf-8"))

    def __repr__(self) -> str:
        shown = {k: ("****" if k == "x-api-key" else v) for k, v in self.headers.items()}
        return f"Request(method={self.method!r}, url={self.url!r}, headers={shown!r})"
