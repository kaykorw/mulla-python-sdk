from __future__ import annotations

import math
import re
from collections.abc import Mapping
from datetime import date, datetime
from enum import Enum
from typing import Any
from urllib.parse import quote

from ..errors import InvalidArgumentError

_TOKEN_QUERY = re.compile(r"([?&](?:token)=)[^&#]*")


def redact_url(url: str) -> str:
    """Hides checkout session tokens in URLs before they reach a log."""
    return _TOKEN_QUERY.sub(r"\1***", url)


def to_wire(value: Any) -> Any:
    """Normalises a request body: drops ``None``, enums to values, dates to ISO-8601, recursively."""
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(k): to_wire(v) for k, v in value.items() if v is not None}
    if isinstance(value, (list, tuple)):
        return [to_wire(v) for v in value if v is not None]
    if isinstance(value, float) and not math.isfinite(value):
        raise InvalidArgumentError("Numbers sent to Mulla must be finite.")
    return value


def query_string(params: Mapping[str, Any] | None) -> str:
    """RFC 3986 query string. ``None`` dropped, booleans as ``true``/``false``, enums as values."""
    if not params:
        return ""
    parts: list[str] = []
    for key, value in params.items():
        if value is None:
            continue
        if isinstance(value, bool):
            text = "true" if value else "false"
        elif isinstance(value, Enum):
            text = str(value.value)
        elif isinstance(value, (datetime, date)):
            text = value.isoformat()
        else:
            text = str(value)
        parts.append(f"{quote(str(key), safe='')}={quote(text, safe='')}")
    return "?" + "&".join(parts) if parts else ""


def path_id(value: str, label: str = "id") -> str:
    """URL-encodes an id after checking it is not empty or a path segment like ``..``."""
    if not isinstance(value, str) or value.strip() == "":
        raise InvalidArgumentError(f"The {label} cannot be empty.")
    if value in (".", ".."):
        raise InvalidArgumentError(f'The {label} "{value}" is not valid.')
    return quote(value, safe="")
