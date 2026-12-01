from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Response:
    """An HTTP response. Header names are lower-case."""

    status_code: int
    headers: Mapping[str, str] = field(default_factory=dict)
    body: bytes = b""

    def __post_init__(self) -> None:
        object.__setattr__(self, "headers", {str(k).lower(): str(v) for k, v in self.headers.items()})

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    @property
    def is_success(self) -> bool:
        return 200 <= self.status_code < 300

    def header(self, name: str) -> str | None:
        return self.headers.get(name.lower())

    def json(self) -> Any:
        """Decoded JSON body. Raises ``ValueError`` when the body is not JSON."""
        return json.loads(self.body.decode("utf-8")) if self.body.strip() else None

    def json_or_none(self) -> Any:
        try:
            return self.json()
        except ValueError:
            return None

    @classmethod
    def from_json(
        cls, data: Any, status_code: int = 200, headers: Mapping[str, str] | None = None
    ) -> Response:
        merged = {"content-type": "application/json", **{k.lower(): v for k, v in (headers or {}).items()}}
        return cls(status_code, merged, json.dumps(data).encode("utf-8"))
