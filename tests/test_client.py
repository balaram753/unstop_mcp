import asyncio

import httpx2
import pytest
from helpers import FakeUnstop, listing

from unstop_mcp.client import CACHE_SECONDS, MAX_OPEN_PAGES, UnstopClient, UnstopError

OPEN = ("hackathons", "open")


def test_short_page_does_not_stop_the_scan():
    fake = FakeUnstop({OPEN: [[listing(1)], [listing(2), listing(3)], [listing(4)]]})
    snap = asyncio.run(fake.client().open_listings("hackathons"))
    assert [i["id"] for i in snap.items] == [1, 2, 3, 4]
    assert snap.complete


def test_cache_is_shared_and_expires():
    fake = FakeUnstop({OPEN: [[listing(1)]]})

    async def run():
        client = fake.client()
        await asyncio.gather(*(client.open_listings("hackathons") for _ in range(5)))
        assert len(fake.requests) == 1
        fake.time = CACHE_SECONDS + 1
        await client.open_listings("hackathons")
        assert len(fake.requests) == 2

    asyncio.run(run())


def test_failed_page_is_flagged_and_not_cached():
    fake = FakeUnstop({OPEN: [[listing(1)], 500, [listing(3)]]})

    async def run():
        client = fake.client()
        snap = await client.open_listings("hackathons")
        assert ([i["id"] for i in snap.items], snap.complete) == ([1, 3], False)
        fake.pages[OPEN][1] = [listing(2)]
        assert (await client.open_listings("hackathons")).complete

    asyncio.run(run())


def test_page_cap_is_flagged():
    fake = FakeUnstop({OPEN: [[listing(n)] for n in range(MAX_OPEN_PAGES + 5)]})
    snap = asyncio.run(fake.client().open_listings("hackathons"))
    assert (len(snap.items), snap.total, snap.complete) == (MAX_OPEN_PAGES, MAX_OPEN_PAGES + 5, False)


def test_closed_merges_both_statuses():
    fake = FakeUnstop({("hackathons", "closed"): [[listing(1)]], ("hackathons", "expired"): [[listing(1), listing(2)]]})
    snap = asyncio.run(fake.client().closed_listings("hackathons", "ai"))
    assert [i["id"] for i in snap.items] == [1, 2]
    assert {r.url.params["searchTerm"] for r in fake.requests} == {"ai"}


def test_bad_kind_and_missing_listing():
    fake = FakeUnstop()
    with pytest.raises(UnstopError, match="Unknown type"):
        asyncio.run(fake.client().open_listings("banana"))
    assert not fake.requests
    with pytest.raises(UnstopError, match="no public listing"):
        asyncio.run(fake.client().details(9))


@pytest.mark.parametrize("reply,tries,message", [(httpx2.Response(503), 2, "503 after 2 tries"), (httpx2.Response(403), 1, "403"), (httpx2.Response(200, text="<html>"), 1, "blocking"), (httpx2.Response(200, json={"x": 1}), 1, "changed shape")])
def test_bad_replies_are_explained(reply, tries, message):
    seen = []

    def handler(request):
        seen.append(request)
        return reply

    with pytest.raises(UnstopError, match=message):
        asyncio.run(UnstopClient(httpx2.MockTransport(handler), retry_delays=(0,)).details(1))
    assert len(seen) == tries


def test_offline_is_explained():
    def handler(request):
        raise httpx2.ConnectError("down")

    with pytest.raises(UnstopError, match="could not be reached"):
        asyncio.run(UnstopClient(httpx2.MockTransport(handler), retry_delays=(0,)).details(1))


def test_listings_unstop_leaves_out_are_flagged_but_cached():
    fake = FakeUnstop({OPEN: [[listing(1), listing(2)], [listing(2)]]})

    async def run():
        client = fake.client()
        snap = await client.open_listings("hackathons")
        assert (len(snap.items), snap.total, snap.complete) == (2, 3, False)
        await client.open_listings("hackathons")
        assert len(fake.requests) == 2

    asyncio.run(run())
