from __future__ import annotations

from typing import Any

import pytest

from mulla import AsyncMullaClient, MullaClient
from mulla.testing import FakeTransport

TEST_KEY = "sk_test_abc123_s3cr3tvalue"
LIVE_KEY = "sk_live_abc123_s3cr3tvalue"
BASE = "https://mfs.kayko.dev/gateway/v1"


@pytest.fixture
def fake() -> FakeTransport:
    return FakeTransport()


@pytest.fixture
def sleeps() -> list[float]:
    return []


def make_client(fake: FakeTransport, sleeps: list[float] | None = None, **options: Any) -> MullaClient:
    recorded = sleeps if sleeps is not None else []
    return MullaClient(TEST_KEY, transport=fake, sleep=recorded.append, **options)


def make_async_client(
    fake: FakeTransport, sleeps: list[float] | None = None, **options: Any
) -> AsyncMullaClient:
    recorded = sleeps if sleeps is not None else []
    return AsyncMullaClient(TEST_KEY, transport=fake, sleep=recorded.append, **options)


@pytest.fixture
def client(fake: FakeTransport, sleeps: list[float]) -> MullaClient:
    return make_client(fake, sleeps)


@pytest.fixture
def aclient(fake: FakeTransport, sleeps: list[float]) -> AsyncMullaClient:
    return make_async_client(fake, sleeps)
