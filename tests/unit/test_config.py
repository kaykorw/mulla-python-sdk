from __future__ import annotations

import logging

import pytest

from mulla import (
    DefaultEnvironmentResolver,
    Environment,
    ExponentialBackoff,
    InvalidArgumentError,
    MullaClient,
)
from mulla._support.uuid import is_valid_v4, uuid_from_seed
from mulla.testing import FakeTransport
from tests.conftest import LIVE_KEY, TEST_KEY


def test_key_string_is_enough() -> None:
    client = MullaClient(TEST_KEY)
    assert client.environment is Environment.TEST
    assert not client.is_live
    assert client.base_url == "https://mfs.kayko.dev/gateway/v1"


def test_live_key_uses_production() -> None:
    client = MullaClient(LIVE_KEY)
    assert client.environment is Environment.PRODUCTION
    assert client.is_live
    assert client.base_url == "https://core.mulla.app/gateway/v1"


@pytest.mark.parametrize(
    "key", ["", "   ", None, "pk_test_abc_1", "sk_test_", "sk_prod_abc_123", "sk_test_abc"]
)
def test_rejects_bad_keys(key: str | None) -> None:
    with pytest.raises(InvalidArgumentError):
        MullaClient(key)


def test_missing_key_explains_env_vars() -> None:
    with pytest.raises(InvalidArgumentError, match="does not read environment variables"):
        MullaClient()


def test_unknown_option_suggests_snake_case() -> None:
    with pytest.raises(InvalidArgumentError, match='baseUrl \\(did you mean "base_url"\\?\\)'):
        MullaClient(TEST_KEY, baseUrl="https://x.test")  # type: ignore[call-arg]


def test_unknown_option_lists_allowed() -> None:
    with pytest.raises(InvalidArgumentError, match="Allowed: api_key"):
        MullaClient(TEST_KEY, colour="blue")  # type: ignore[call-arg]


def test_environment_must_match_key() -> None:
    assert MullaClient(TEST_KEY, environment="test").environment is Environment.TEST
    assert MullaClient(LIVE_KEY, environment=Environment.PRODUCTION).is_live
    with pytest.raises(InvalidArgumentError, match="matching environment"):
        MullaClient(TEST_KEY, environment=Environment.PRODUCTION)
    with pytest.raises(InvalidArgumentError, match=r"Environment\.TEST or Environment\.PRODUCTION"):
        MullaClient(TEST_KEY, environment="sandbox")


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("https://api.example.com/gateway", "https://api.example.com/gateway/v1"),
        ("https://api.example.com/gateway/", "https://api.example.com/gateway/v1"),
        ("https://api.example.com/gateway/v2", "https://api.example.com/gateway/v2"),
        ("http://localhost:3000/gateway", "http://localhost:3000/gateway/v1"),
        ("http://127.0.0.1:3000", "http://127.0.0.1:3000/v1"),
        ("http://mulla.test/gateway", "http://mulla.test/gateway/v1"),
        ("http://api.localhost/gateway", "http://api.localhost/gateway/v1"),
    ],
)
def test_base_url_is_versioned(given: str, expected: str) -> None:
    assert MullaClient(TEST_KEY, base_url=given).base_url == expected


@pytest.mark.parametrize(
    "url",
    [
        "http://api.example.com",
        "ftp://api.example.com",
        "https://user:pass@api.example.com",
        "https://api.example.com/?x=1",
        "https://api.example.com/#frag",
        "not a url",
    ],
)
def test_unsafe_base_urls_rejected(url: str) -> None:
    with pytest.raises(InvalidArgumentError):
        MullaClient(TEST_KEY, base_url=url)


def test_custom_resolver() -> None:
    resolver = DefaultEnvironmentResolver({"test": "https://staging.example.com/gateway", "live": None})
    assert (
        MullaClient(TEST_KEY, environment_resolver=resolver).base_url
        == "https://staging.example.com/gateway/v1"
    )
    with pytest.raises(InvalidArgumentError, match="No Mulla API URL"):
        MullaClient(LIVE_KEY, environment_resolver=resolver)


def test_default_device_id_is_stable_v4_per_key() -> None:
    first = MullaClient(TEST_KEY).config.device_id
    assert first == MullaClient(TEST_KEY).config.device_id
    assert is_valid_v4(first)
    assert first == uuid_from_seed("mulla-python:abc123")


def test_device_id_seed_matches_other_sdks() -> None:
    # Same value mulla-php computes for Uuid::fromSeed("mulla-php:abc123").
    assert uuid_from_seed("mulla-php:abc123") == "a0c1844d-90b2-413f-8aa9-ce8251d2e477"


def test_device_id_must_be_v4() -> None:
    MullaClient(TEST_KEY, device_id="0b3c2a8e-1b3d-4e5f-9a7b-0c1d2e3f4a5b")
    with pytest.raises(InvalidArgumentError, match="UUID v4"):
        MullaClient(TEST_KEY, device_id="not-a-uuid")


@pytest.mark.parametrize("value", [0, -1, float("inf"), "30", True])
def test_timeouts_must_be_positive(value: object) -> None:
    with pytest.raises(InvalidArgumentError):
        MullaClient(TEST_KEY, timeout=value)  # type: ignore[arg-type]
    with pytest.raises(InvalidArgumentError):
        MullaClient(TEST_KEY, connect_timeout=value)  # type: ignore[arg-type]


def test_retry_options() -> None:
    assert MullaClient(TEST_KEY, max_retries=0).config.retry_strategy.max_retries == 0  # type: ignore[attr-defined]
    with pytest.raises(InvalidArgumentError, match="max_retries"):
        MullaClient(TEST_KEY, max_retries=-1)
    with pytest.raises(InvalidArgumentError, match="not both"):
        MullaClient(TEST_KEY, max_retries=1, retry_strategy=ExponentialBackoff(3))


def test_lang() -> None:
    assert MullaClient(TEST_KEY, lang="rw").config.lang is not None
    with pytest.raises(InvalidArgumentError, match="en, fr, rw, sw"):
        MullaClient(TEST_KEY, lang="de")


def test_app_info_formats_user_agent() -> None:
    client = MullaClient(
        TEST_KEY, app_info={"name": "my-shop", "version": "1.4.0", "url": "https://shop.example"}
    )
    assert client.config.user_agent.endswith(" my-shop/1.4.0 (+https://shop.example)")
    assert client.config.user_agent.startswith("mulla-python/")


@pytest.mark.parametrize(
    "info",
    [
        {"version": "1"},
        {"name": "my shop"},
        {"name": "shop", "version": "1 0"},
        {"name": "shop", "extra": "x"},
        {"name": "shop", "url": "javascript:alert(1)"},
        {"name": "shop\r\nx-evil: 1"},
        ["shop"],
    ],
)
def test_app_info_validation(info: object) -> None:
    with pytest.raises(InvalidArgumentError):
        MullaClient(TEST_KEY, app_info=info)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("url", "ok"),
    [
        ("https://shop.example/hook", True),
        ("http://localhost:8000/hook", True),
        ("http://shop.example/hook", False),
        ("https://u:p@shop.example/hook", False),
        ("https://shop.example/hook#x", False),
    ],
)
def test_webhook_url_validation(url: str, ok: bool) -> None:
    if ok:
        assert MullaClient(TEST_KEY, webhook_url=url).config.webhook_url == url
    else:
        with pytest.raises(InvalidArgumentError):
            MullaClient(TEST_KEY, webhook_url=url)


def test_secrets_are_masked_in_repr() -> None:
    client = MullaClient(TEST_KEY, webhook_secret="whsec_supersecret")
    for text in (repr(client), repr(client.config), str(client.config)):
        assert "s3cr3tvalue" not in text
        assert "supersecret" not in text
    assert client.masked_api_key == "sk_test_abc123_****"


def test_logger_and_middleware_validation() -> None:
    MullaClient(TEST_KEY, logger=logging.getLogger("x"))
    MullaClient(TEST_KEY, logger=lambda level, message, context: None)
    with pytest.raises(InvalidArgumentError):
        MullaClient(TEST_KEY, logger="nope")  # type: ignore[arg-type]
    with pytest.raises(InvalidArgumentError):
        MullaClient(TEST_KEY, middleware=["nope"])


def test_sync_client_rejects_async_transport() -> None:
    class AsyncOnly:
        async def send(self, request: object) -> object:
            return None

    with pytest.raises(InvalidArgumentError, match="AsyncMullaClient"):
        MullaClient(TEST_KEY, transport=AsyncOnly())


def test_options_dict_as_first_argument_is_explained() -> None:
    with pytest.raises(InvalidArgumentError, match="keyword arguments"):
        MullaClient({"api_key": TEST_KEY})  # type: ignore[arg-type]


def test_services_are_lazy_and_cached() -> None:
    client = MullaClient(TEST_KEY, transport=FakeTransport())
    assert client.charges is client.charges
    assert "invoices" not in vars(client)
    _ = client.invoices
    assert "invoices" in vars(client)


def test_context_manager_closes() -> None:
    with MullaClient(TEST_KEY) as client:
        assert client.environment is Environment.TEST
