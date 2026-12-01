"""Iterator: list results page through automatically.

``for charge in client.charges.list():`` walks every page, fetching the next one only when needed.
``page.data`` is the current page only.
"""

from __future__ import annotations

import math
from collections.abc import AsyncIterator, Awaitable, Iterator, Mapping, Sequence
from typing import Any, Callable, Generic, TypeVar

from ._base import BaseModel

T = TypeVar("T", bound=BaseModel)


def _int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _page_info(model: type[T], response: Any) -> tuple[list[T], int, int, int, int]:
    """Parses ``{data, total, page, limit, total_pages}`` or a bare JSON list."""
    if isinstance(response, list):
        items = [model(item) for item in response if isinstance(item, Mapping)]
        return items, len(items), 1, max(1, len(items)), 1
    if not isinstance(response, Mapping):
        response = {}
    raw_items = response.get("data")
    items = (
        [model(item) for item in raw_items if isinstance(item, Mapping)]
        if isinstance(raw_items, list)
        else []
    )
    limit = _int(response.get("limit"), len(items))
    total = _int(response.get("total"), len(items))
    page = _int(response.get("page"), 1)
    fallback_pages = math.ceil(total / limit) if limit > 0 else 1
    total_pages = _int(response.get("total_pages"), fallback_pages)
    return items, total, page, max(1, limit), total_pages


class _PageBase(Generic[T]):
    def __init__(self, data: Sequence[T], *, total: int, page: int, limit: int, total_pages: int) -> None:
        self.data: list[T] = list(data)
        self.total = total
        self.page = page
        self.limit = limit
        self.total_pages = total_pages

    def __len__(self) -> int:
        """Items on this page only."""
        return len(self.data)

    def __bool__(self) -> bool:
        return True

    def is_empty(self) -> bool:
        return not self.data

    def first(self) -> T | None:
        return self.data[0] if self.data else None

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(page={self.page}/{self.total_pages}, items={len(self.data)}, "
            f"total={self.total})"
        )


class Collection(_PageBase[T]):
    def __init__(
        self,
        data: Sequence[T],
        *,
        total: int,
        page: int,
        limit: int,
        total_pages: int,
        page_fetcher: Callable[[int], Collection[T]] | None = None,
    ) -> None:
        super().__init__(data, total=total, page=page, limit=limit, total_pages=total_pages)
        self._fetch = page_fetcher

    @classmethod
    def from_response(
        cls,
        model: type[T],
        response: Any,
        page_fetcher: Callable[[int], Collection[T]] | None = None,
    ) -> Collection[T]:
        items, total, page, limit, total_pages = _page_info(model, response)
        fetcher = None if isinstance(response, list) else page_fetcher
        return cls(items, total=total, page=page, limit=limit, total_pages=total_pages, page_fetcher=fetcher)

    def has_more(self) -> bool:
        return self.page < self.total_pages and self._fetch is not None

    def next_page(self) -> Collection[T] | None:
        if self._fetch is None or self.page >= self.total_pages:
            return None
        return self._fetch(self.page + 1)

    def __iter__(self) -> Iterator[T]:
        """Every item on every page, loading pages lazily."""
        page: Collection[T] | None = self
        while page is not None:
            yield from page.data
            page = page.next_page()
            if page is not None and page.is_empty():
                return

    def auto_paging_iter(self) -> Iterator[T]:
        return iter(self)


class AsyncCollection(_PageBase[T]):
    def __init__(
        self,
        data: Sequence[T],
        *,
        total: int,
        page: int,
        limit: int,
        total_pages: int,
        page_fetcher: Callable[[int], Awaitable[AsyncCollection[T]]] | None = None,
    ) -> None:
        super().__init__(data, total=total, page=page, limit=limit, total_pages=total_pages)
        self._fetch = page_fetcher

    @classmethod
    def from_response(
        cls,
        model: type[T],
        response: Any,
        page_fetcher: Callable[[int], Awaitable[AsyncCollection[T]]] | None = None,
    ) -> AsyncCollection[T]:
        items, total, page, limit, total_pages = _page_info(model, response)
        fetcher = None if isinstance(response, list) else page_fetcher
        return cls(items, total=total, page=page, limit=limit, total_pages=total_pages, page_fetcher=fetcher)

    def has_more(self) -> bool:
        return self.page < self.total_pages and self._fetch is not None

    async def next_page(self) -> AsyncCollection[T] | None:
        if self._fetch is None or self.page >= self.total_pages:
            return None
        return await self._fetch(self.page + 1)

    def __iter__(self) -> Iterator[T]:
        """Items on this page only (use ``async for`` to walk every page)."""
        return iter(self.data)

    async def __aiter__(self) -> AsyncIterator[T]:
        page: AsyncCollection[T] | None = self
        while page is not None:
            for item in page.data:
                yield item
            page = await page.next_page()
            if page is not None and page.is_empty():
                return
