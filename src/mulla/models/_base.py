from __future__ import annotations

import math
import re
from collections.abc import Mapping
from datetime import datetime
from typing import Any, TypeVar, Union

from ..enums import _StrEnum

Number = Union[int, float]
_E = TypeVar("_E", bound=_StrEnum)
_FRACTION = re.compile(r"\.(\d+)")


def _str(d: Mapping[str, Any], key: str) -> str | None:
    value = d.get(key)
    if value is None or isinstance(value, (dict, list)):
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _bool(d: Mapping[str, Any], key: str) -> bool | None:
    value = d.get(key)
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("1", "true", "yes", "on"):
            return True
        if lowered in ("0", "false", "no", "off", ""):
            return False
    return None


def _money(d: Mapping[str, Any], key: str) -> Number | None:
    """Money values: ``int`` when whole (RWF has no minor unit), ``float`` otherwise."""
    value = d.get(key)
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return int(number) if number.is_integer() else number


def _int(d: Mapping[str, Any], key: str) -> int | None:
    number = _money(d, key)
    return int(number) if number is not None else None


def parse_datetime(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    # Python 3.9/3.10 only accept 3 or 6 fractional digits.
    text = _FRACTION.sub(lambda m: "." + (m.group(1) + "000000")[:6], text, count=1)
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _date(d: Mapping[str, Any], key: str) -> datetime | None:
    return parse_datetime(d.get(key))


def _dict(d: Mapping[str, Any], key: str) -> dict[str, Any] | None:
    value = d.get(key)
    return dict(value) if isinstance(value, Mapping) else None


def _list(d: Mapping[str, Any], key: str) -> list[Any]:
    value = d.get(key)
    return list(value) if isinstance(value, list) else []


def _enum(d: Mapping[str, Any], key: str, enum: type[_E]) -> _E | None:
    """Unknown values map to ``None`` so a new server status never breaks old SDKs (raw keeps it)."""
    return enum.try_from(d.get(key))


def _relation_id(d: Mapping[str, Any], key: str) -> str | None:
    """Id of a relation returned either as a string id or as an embedded object."""
    value = d.get(key)
    if isinstance(value, Mapping):
        inner = value.get("id")
        return None if inner is None or isinstance(inner, (dict, list)) else str(inner)
    return _str(d, key)


class BaseModel:
    """Template Method: subclasses map ``raw`` API fields onto typed attributes in ``_hydrate``.

    The raw API data stays readable by key, so ``charge["reference"]``, ``charge.get("x")`` and
    fields the SDK does not know yet always work. ``to_dict()`` returns the raw data.
    """

    raw: dict[str, Any]

    def __init__(self, data: Mapping[str, Any] | None = None) -> None:
        object.__setattr__(self, "raw", dict(data or {}))
        self._hydrate(self.raw)

    def _hydrate(self, d: Mapping[str, Any]) -> None:
        """Overridden by each model."""

    def _set(self, **values: Any) -> None:
        for name, value in values.items():
            object.__setattr__(self, name, value)

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError(f"{type(self).__name__} is read-only.")

    def __getitem__(self, key: str) -> Any:
        return self.raw[key]

    def __contains__(self, key: object) -> bool:
        return key in self.raw

    def get(self, key: str, default: Any = None) -> Any:
        return self.raw.get(key, default)

    def __eq__(self, other: object) -> bool:
        return type(self) is type(other) and isinstance(other, BaseModel) and self.raw == other.raw

    def __hash__(self) -> int:
        return hash((type(self).__name__, self.raw.get("id")))

    def to_dict(self) -> dict[str, Any]:
        return dict(self.raw)

    def __repr__(self) -> str:
        ident = self.raw.get("id")
        status = self.raw.get("status")
        parts = [f"id={ident!r}"] if ident is not None else []
        if status is not None:
            parts.append(f"status={status!r}")
        return f"{type(self).__name__}({', '.join(parts)})"


class MullaObject(BaseModel):
    """A generic API object (banks, countries, messages...). Fields are attributes and keys."""

    def __getattr__(self, name: str) -> Any:
        raw = object.__getattribute__(self, "raw")
        if name in raw:
            return raw[name]
        raise AttributeError(f"MullaObject has no field {name!r}")
