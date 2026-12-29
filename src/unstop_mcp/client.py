"""Small, polite client for Unstop's public listing endpoints."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx2

from .models import KINDS

BASE = "https://unstop.com/api/public"
PAGE_SIZE = 100
MAX_OPEN_PAGES = 15
MAX_CLOSED_PAGES = 3
CACHE_SECONDS = 30 * 60
MAX_CACHE_ENTRIES = 100
CONCURRENCY = 2
RETRY_DELAYS = (1.0, 3.0)


class UnstopError(Exception):
    """A problem worth showing to the user as is."""


@dataclass(frozen=True)
class Snapshot:
    items: list[dict]
    total: int
    failed: bool = False

    @property
    def complete(self) -> bool:
        # Unstop's own pages repeat some listings and leave others out, so compare counts.
        return not self.failed and len(self.items) >= self.total


class UnstopClient:
    def __init__(
        self,
        transport: httpx2.AsyncBaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
        retry_delays: tuple[float, ...] = RETRY_DELAYS,
    ) -> None:
        self._http = httpx2.AsyncClient(
            transport=transport,
            timeout=30,
            headers={"User-Agent": "unstop-mcp/0.1", "Accept": "application/json"},
        )
        self._clock = clock
        self._delays = retry_delays
        self._slots = asyncio.Semaphore(CONCURRENCY)
        self._cache: dict[tuple, tuple[float, Any]] = {}
        self._locks: dict[tuple, asyncio.Lock] = {}

    async def _get(self, path: str, params: dict | None = None) -> dict:
        for delay in (*self._delays, None):
            problem = "Unstop could not be reached"
            try:
                async with self._slots:
                    response = await self._http.get(f"{BASE}/{path}", params=params)
                if response.status_code == 200:
                    body = response.json()
                    data = body.get("data") if isinstance(body, dict) else None
                    if isinstance(data, dict):
                        return data
                    raise UnstopError("Unstop's response has changed shape. This server needs an update.")
                problem = f"Unstop answered with HTTP {response.status_code}"
                if response.status_code != 429 and response.status_code < 500:
                    raise UnstopError(f"{problem}.")
            except httpx2.TransportError:
                pass
            except ValueError as error:
                raise UnstopError("Unstop sent something other than listing data. It may be blocking requests.") from error
            if delay is not None:
                await asyncio.sleep(delay)
        raise UnstopError(f"{problem} after {len(self._delays) + 1} tries. Try again later.")

    async def _cached(self, key: tuple, fetch: Callable[[], Any], keep: Callable[[Any], bool] = lambda _: True) -> Any:
        async with self._locks.setdefault(key, asyncio.Lock()):
            hit = self._cache.get(key)
            if hit and self._clock() - hit[0] < CACHE_SECONDS:
                return hit[1]
            value = await fetch()
            if keep(value):
                while len(self._cache) >= MAX_CACHE_ENTRIES:
                    self._cache.pop(next(iter(self._cache)))
                self._cache[key] = (self._clock(), value)
            return value

    async def _scan(self, kind: str, status: str, max_pages: int, keyword: str | None = None) -> Snapshot:
        params = {"opportunity": kind, "oppstatus": status, "per_page": PAGE_SIZE}
        if keyword:
            params["searchTerm"] = keyword
        path = "opportunity/search-result"
        first = await self._get(path, {**params, "page": 1})
        # Pages can be short, so trust last_page rather than the item count.
        last = first.get("last_page") or 1
        rest = await asyncio.gather(
            *(self._get(path, {**params, "page": n}) for n in range(2, min(last, max_pages) + 1)),
            return_exceptions=True,
        )
        items = {}
        for page in (first, *rest):
            if isinstance(page, UnstopError):
                continue
            if isinstance(page, BaseException):
                raise page
            items.update({raw["id"]: raw for raw in page.get("data") or []})
        failed = any(isinstance(page, UnstopError) for page in rest)
        return Snapshot(list(items.values()), first.get("total") or len(items), failed)

    async def open_listings(self, kind: str) -> Snapshot:
        if kind not in KINDS:
            raise UnstopError(f"Unknown type {kind!r}. Use one of: {', '.join(KINDS)}.")
        return await self._cached(
            ("open", kind), lambda: self._scan(kind, "open", MAX_OPEN_PAGES), lambda snap: not snap.failed
        )

    async def closed_listings(self, kind: str, keyword: str) -> Snapshot:
        if kind not in KINDS:
            raise UnstopError(f"Unknown type {kind!r}. Use one of: {', '.join(KINDS)}.")

        async def fetch() -> Snapshot:
            # Unstop splits past listings across two statuses.
            parts = [await self._scan(kind, s, MAX_CLOSED_PAGES, keyword) for s in ("closed", "expired")]
            items = {raw["id"]: raw for part in parts for raw in part.items}
            return Snapshot(list(items.values()), sum(p.total for p in parts), any(p.failed for p in parts))

        return await self._cached(("closed", kind, keyword.lower()), fetch, lambda snap: not snap.failed)

    async def details(self, listing_id: int) -> dict:
        async def fetch() -> dict:
            data = await self._get(f"competition/{listing_id}")
            if not data.get("competition"):
                raise UnstopError(f"Unstop has no public listing with ID {listing_id}.")
            return data["competition"]

        return await self._cached(("details", listing_id), fetch)
