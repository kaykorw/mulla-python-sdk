"""Which Mulla server a key talks to.

The key prefix decides: ``sk_test_`` keys use the sandbox, ``sk_live_`` keys use production.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from enum import Enum
from typing import Protocol, runtime_checkable
from urllib.parse import urlsplit

from .errors import InvalidArgumentError

_KEY = re.compile(r"^sk_(live|test)_[A-Za-z0-9]+_")


class Environment(str, Enum):
    """``Environment.TEST`` (sandbox, no real money) or ``Environment.PRODUCTION`` (live)."""

    TEST = "test"
    PRODUCTION = "live"

    @classmethod
    def from_api_key(cls, api_key: str) -> Environment:
        match = _KEY.match(api_key) if isinstance(api_key, str) else None
        if match is None:
            raise InvalidArgumentError(
                'Invalid Mulla secret key. Expected the format "sk_test_<id>_<secret>" or "sk_live_<id>_<secret>".'
            )
        return cls.PRODUCTION if match.group(1) == "live" else cls.TEST

    @property
    def is_live(self) -> bool:
        return self is Environment.PRODUCTION

    @property
    def label(self) -> str:
        return "Production" if self.is_live else "Sandbox"


@runtime_checkable
class EnvironmentResolver(Protocol):
    """Strategy: turns an environment (and an optional configured URL) into the versioned API base URL."""

    def resolve_base_url(self, environment: Environment, configured_base_url: str | None) -> str: ...


_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "host.docker.internal"}


def _is_local_host(host: str) -> bool:
    return host in _LOCAL_HOSTS or host.endswith(".localhost") or host.endswith(".test")


class DefaultEnvironmentResolver:
    """Official hosts per environment. A configured ``base_url`` wins, but must be HTTPS (HTTP only locally)."""

    API_VERSION = "v1"
    OFFICIAL_BASE_URLS: Mapping[str, str] = {
        "live": "https://core.mulla.app/gateway",
        "test": "https://mfs.kayko.dev/gateway",
    }

    def __init__(self, base_urls: Mapping[str, str | None] | None = None) -> None:
        self._base_urls: Mapping[str, str | None] = (
            dict(base_urls) if base_urls is not None else dict(self.OFFICIAL_BASE_URLS)
        )

    def resolve_base_url(self, environment: Environment, configured_base_url: str | None) -> str:
        url = configured_base_url or self._base_urls.get(environment.value)
        if not url:
            raise InvalidArgumentError(
                f"No Mulla API URL is configured for the {environment.value} environment. "
                'Pass the "base_url" option.'
            )
        self._assert_safe_url(url)
        return self.with_version(url)

    @staticmethod
    def _assert_safe_url(url: str) -> None:
        try:
            parts = urlsplit(url)
            host = (parts.hostname or "").lower()
            _ = parts.port
        except ValueError:
            raise InvalidArgumentError(f'The Mulla base URL "{url}" is not a valid URL.') from None
        if not parts.scheme or not host:
            raise InvalidArgumentError(f'The Mulla base URL "{url}" is not a valid URL.')
        if parts.username or parts.password or parts.query or parts.fragment or "#" in url:
            raise InvalidArgumentError(
                "The Mulla base URL must not contain credentials, a query string or a fragment."
            )
        scheme = parts.scheme.lower()
        if scheme == "https" or (scheme == "http" and _is_local_host(host)):
            return
        raise InvalidArgumentError(
            f'The Mulla base URL must use https:// (got "{scheme}://{host}"). '
            "Plain http is only allowed for localhost."
        )

    @classmethod
    def with_version(cls, url: str) -> str:
        """Accepts ``https://host/gateway`` or ``https://host/gateway/v1``; returns the versioned form."""
        url = url.rstrip("/")
        return url if re.search(r"/v\d+$", url) else f"{url}/{cls.API_VERSION}"
