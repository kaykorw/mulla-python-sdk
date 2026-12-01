from __future__ import annotations

import hashlib
import os
import re

_V4 = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$", re.IGNORECASE)
_ANY = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)


def _format(raw: bytes) -> str:
    b = bytearray(raw[:16])
    b[6] = (b[6] & 0x0F) | 0x40
    b[8] = (b[8] & 0x3F) | 0x80
    h = b.hex()
    return f"{h[0:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:32]}"


def uuid_v4() -> str:
    """Random RFC 4122 version-4 UUID."""
    return _format(os.urandom(16))


def uuid_from_seed(seed: str) -> str:
    """Deterministic UUID with the v4 layout, derived from ``seed`` (same algorithm as every Mulla SDK)."""
    return _format(hashlib.sha256(seed.encode("utf-8")).digest())


def is_valid_v4(value: str) -> bool:
    return bool(_V4.match(value))


def is_valid_uuid(value: str) -> bool:
    return bool(_ANY.match(value))
