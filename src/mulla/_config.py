from __future__ import annotations

import asyncio
import inspect
import math
import platform
import re
import time
from collections.abc import Awaitable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Callable, Optional
from urllib.parse import urlsplit

from ._http.middleware import LoggerLike
from ._http.retry import ExponentialBackoff, RetryStrategy
from ._support.uuid import is_valid_v4, uuid_from_seed
from ._version import PLATFORM, VERSION
from .enums import Language
from .environment import DefaultEnvironmentResolver, Environment, EnvironmentResolver
from .errors import InvalidArgumentError

OPTIONS = (
    "api_key",
    "environment",
    "base_url",
    "webhook_secret",
    "webhook_url",
    "timeout",
    "connect_timeout",
    "max_retries",
    "lang",
    "device_id",
    "app_info",
    "logger",
    "middleware",
    "transport",
    "retry_strategy",
    "environment_resolver",
    "sleep",
)
_APP_TOKEN = re.compile(r"^[A-Za-z0-9._~@+-]{1,64}$")
_LOCAL_WEBHOOK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def _snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def reject_unknown_options(unknown: Mapping[str, Any]) -> None:
    if not unknown:
        return
    hints = []
    for key in unknown:
        snake = _snake(key)
        hints.append(f'{key} (did you mean "{snake}"?)' if snake in OPTIONS and snake != key else key)
    raise InvalidArgumentError(f"Unknown Mulla option(s): {', '.join(hints)}. Allowed: {', '.join(OPTIONS)}.")


def _blank(value: object) -> bool:
    return value is None or value is False or (isinstance(value, str) and value.strip() == "")


def _positive(name: str, value: object, default: float) -> float:
    if value is None:
        return default
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise InvalidArgumentError(f'The "{name}" option must be a positive number of seconds.')
    return float(value)


def _format_app_info(info: object) -> str:
    if not isinstance(info, Mapping):
        raise InvalidArgumentError(
            'The "app_info" option must be a dict like {"name": "my-shop", "version": "1.4.0"}.'
        )
    unknown = [k for k in info if k not in ("name", "version", "url")]
    if unknown:
        raise InvalidArgumentError(
            f'Unknown "app_info" field(s): {", ".join(map(str, unknown))}. Allowed: name, version, url.'
        )
    name = info.get("name")
    if not isinstance(name, str) or not _APP_TOKEN.match(name):
        raise InvalidArgumentError(
            'The "app_info.name" field is required: 1-64 letters, digits or . _ ~ @ + - (no spaces).'
        )
    version = info.get("version")
    if version is not None and (not isinstance(version, str) or not _APP_TOKEN.match(version)):
        raise InvalidArgumentError(
            'The "app_info.version" field must be 1-64 letters, digits or . _ ~ @ + -.'
        )
    agent = f"{name}/{version}" if version is not None else name
    url = info.get("url")
    if url is not None:
        scheme = urlsplit(url).scheme.lower() if isinstance(url, str) else ""
        if scheme not in ("http", "https") or re.search(r"\s", str(url)) or not urlsplit(str(url)).netloc:
            raise InvalidArgumentError('The "app_info.url" field must be an http(s) URL without spaces.')
        agent += f" (+{url})"
    return agent


def _assert_webhook_url(url: str) -> None:
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
    except ValueError:
        raise InvalidArgumentError(f'The "webhook_url" option "{url}" is not a valid URL.') from None
    if not parts.scheme or not host:
        raise InvalidArgumentError(f'The "webhook_url" option "{url}" is not a valid URL.')
    if parts.username or parts.password or parts.fragment or "#" in url:
        raise InvalidArgumentError('The "webhook_url" option must not contain credentials or a fragment.')
    local = host in _LOCAL_WEBHOOK_HOSTS or host.endswith(".localhost")
    scheme = parts.scheme.lower()
    if scheme != "https" and not (scheme == "http" and local):
        raise InvalidArgumentError(
            'The "webhook_url" option must use https:// (plain http only for localhost).'
        )


def _assert_environment(expected: object, actual: Environment) -> None:
    if expected is None:
        return
    resolved = expected if isinstance(expected, Environment) else None
    if isinstance(expected, str) and resolved is None:
        try:
            resolved = Environment(expected)
        except ValueError:
            resolved = None
    if resolved is None:
        raise InvalidArgumentError(
            'The "environment" option must be Environment.TEST or Environment.PRODUCTION ("test" or "live").'
        )
    if resolved is not actual:
        expected_name = "Environment.PRODUCTION" if resolved.is_live else "Environment.TEST"
        raise InvalidArgumentError(
            f'The "environment" option is {expected_name}, but "api_key" is a {actual.value} key. '
            "Use a key from the matching environment."
        )


def user_agent(app_info: str | None) -> str:
    agent = f"{PLATFORM}/{VERSION} Python/{platform.python_version()}"
    return f"{agent} {app_info}" if app_info else agent


@dataclass(frozen=True)
class MullaConfig:
    """The validated client configuration. Build it through ``MullaClient(...)``."""

    api_key: str = field(repr=False)
    environment: Environment
    base_url: str
    webhook_secret: Optional[str] = field(default=None, repr=False)
    webhook_url: Optional[str] = None
    timeout: float = 30.0
    connect_timeout: float = 10.0
    lang: Optional[Language] = None
    device_id: str = ""
    app_info: Optional[str] = None
    logger: Optional[LoggerLike] = None
    middleware: tuple[object, ...] = ()
    transport: Any = None
    retry_strategy: RetryStrategy = field(default_factory=ExponentialBackoff)
    sleep: Callable[[float], Any] = time.sleep

    @property
    def user_agent(self) -> str:
        return user_agent(self.app_info)

    @property
    def key_id(self) -> str:
        return self.api_key.split("_")[2]

    @property
    def masked_api_key(self) -> str:
        return f"sk_{self.environment.value}_{self.key_id}_****"

    def __repr__(self) -> str:
        return (
            f"MullaConfig(api_key={self.masked_api_key!r}, environment={self.environment.value!r}, "
            f"base_url={self.base_url!r}, webhook_secret={'****' if self.webhook_secret else None!r})"
        )

    async def async_sleep(self, seconds: float) -> None:
        if self.sleep is time.sleep:
            await asyncio.sleep(seconds)
            return
        result = self.sleep(seconds)
        if inspect.isawaitable(result):
            await result

    @classmethod
    def create(
        cls,
        api_key: str | None,
        *,
        environment: Environment | str | None = None,
        base_url: str | None = None,
        webhook_secret: str | None = None,
        webhook_url: str | None = None,
        timeout: float | None = None,
        connect_timeout: float | None = None,
        max_retries: int | None = None,
        lang: Language | str | None = None,
        device_id: str | None = None,
        app_info: Mapping[str, str] | None = None,
        logger: LoggerLike | None = None,
        middleware: Sequence[object] | None = None,
        transport: Any = None,
        retry_strategy: RetryStrategy | None = None,
        environment_resolver: EnvironmentResolver | None = None,
        sleep: Callable[[float], Awaitable[None] | None] | None = None,
    ) -> MullaConfig:
        if _blank(api_key):
            raise InvalidArgumentError(
                'Missing "api_key". Pass your secret key: MullaClient(api_key=secret_key). '
                "The SDK does not read environment variables itself."
            )
        assert isinstance(api_key, str)
        api_key = api_key.strip()
        env = Environment.from_api_key(api_key)
        _assert_environment(environment, env)

        resolver = environment_resolver or DefaultEnvironmentResolver()
        if not isinstance(resolver, EnvironmentResolver):
            raise InvalidArgumentError(
                'The "environment_resolver" option must have resolve_base_url(environment, configured_base_url).'
            )
        resolved_base_url = resolver.resolve_base_url(env, None if _blank(base_url) else base_url)

        if not _blank(webhook_url):
            assert isinstance(webhook_url, str)
            _assert_webhook_url(webhook_url)
        else:
            webhook_url = None

        language: Language | None = None
        if not _blank(lang):
            language = Language.try_from(lang)
            if language is None:
                raise InvalidArgumentError('The "lang" option must be one of: en, fr, rw, sw.')

        if _blank(device_id):
            device_id = uuid_from_seed(f"{PLATFORM}:{api_key.split('_')[2]}")
        elif not isinstance(device_id, str) or not is_valid_v4(device_id):
            raise InvalidArgumentError(
                'The "device_id" option must be a UUID v4 (use str(uuid.uuid4()) to create one).'
            )

        if max_retries is not None and retry_strategy is not None:
            raise InvalidArgumentError(
                'Pass either "max_retries" or "retry_strategy", not both: set the retry count on your strategy.'
            )
        if retry_strategy is not None and not isinstance(retry_strategy, RetryStrategy):
            raise InvalidArgumentError('The "retry_strategy" option must have should_retry() and delay().')
        strategy = retry_strategy or ExponentialBackoff(2 if max_retries is None else max_retries)

        if logger is not None and not (callable(logger) or hasattr(logger, "log")):
            raise InvalidArgumentError('The "logger" option must be a logging.Logger or a callable.')
        if sleep is not None and not callable(sleep):
            raise InvalidArgumentError('The "sleep" option must be a callable taking seconds.')
        layers = tuple(middleware or ())
        for layer in layers:
            if not (callable(layer) or hasattr(layer, "handle") or hasattr(layer, "handle_async")):
                raise InvalidArgumentError(
                    "Each Mulla middleware must have handle(request, next) or be a callable."
                )

        return cls(
            api_key=api_key,
            environment=env,
            base_url=resolved_base_url,
            webhook_secret=None if _blank(webhook_secret) else webhook_secret,
            webhook_url=webhook_url,
            timeout=_positive("timeout", timeout, 30.0),
            connect_timeout=_positive("connect_timeout", connect_timeout, 10.0),
            lang=language,
            device_id=device_id,
            app_info=None if app_info is None else _format_app_info(app_info),
            logger=logger,
            middleware=layers,
            transport=transport,
            retry_strategy=strategy,
            sleep=sleep or time.sleep,
        )
