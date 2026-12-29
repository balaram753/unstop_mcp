import asyncio
import json
from datetime import timedelta

import pytest
from helpers import NOW, FakeUnstop, listing, rules
from mcp import Client

from unstop_mcp.server import build_server, main

OPEN = ("hackathons", "open")


def call(fake, tool, now=NOW, **arguments):
    async def run():
        async with Client(build_server(fake.client(), lambda: now)) as client:
            return await client.call_tool(tool, arguments)

    return asyncio.run(run())


def ok(*args, **kwargs):
    result = call(*args, **kwargs)
    assert not result.is_error, result.content
    return result.structured_content


def ids(result):
    return [item["id"] for item in result["results"]]


@pytest.fixture
def profile(tmp_path, monkeypatch):
    path = tmp_path / "profile.json"
    monkeypatch.setenv("UNSTOP_PROFILE", str(path))
    return path


def test_exactly_four_read_only_tools():
    async def run():
        async with Client(build_server(FakeUnstop().client())) as client:
            return (await client.list_tools()).tools

    tools = asyncio.run(run())
    assert {t.name for t in tools} == {"search_opportunities", "get_opportunity", "closing_soon", "match_me"}
    assert all(t.annotations.read_only_hint and t.description for t in tools)


def test_search_filters_and_order():
    fake = FakeUnstop({OPEN: [[
        listing(1, "Robotics", skills=["AI"], ends="2026-12-30T00:00:00+05:30"),
        listing(2, "AI late", ends="2027-02-01T00:00:00+05:30"),
        listing(3, "AI soon", ends="2027-01-01T00:00:00+05:30"),
        listing(4, "AI offline", region="offline", locations=[{"city": "Bangalore"}]),
        listing(5, "Dance"),
    ]]})
    assert ids(ok(fake, "search_opportunities", keyword="ai", mode="online")) == [3, 2, 1]
    assert ids(ok(fake, "search_opportunities", city="bengaluru")) == [4]
    limited = ok(fake, "search_opportunities", limit=2)
    assert (limited["matches"], len(limited["results"])) == (5, 2)
    assert limited["coverage"] == {"hackathons": {"scanned": 5, "total": 5}}


def test_listing_that_closed_since_fetch_is_hidden():
    fake = FakeUnstop({OPEN: [[listing(1, ends="2026-12-29T12:10:00+05:30")]]})
    assert ids(ok(fake, "search_opportunities")) == [1]
    assert ids(ok(fake, "search_opportunities", now=NOW + timedelta(minutes=20))) == []


def test_closed_search():
    past = listing(1, ends="2026-12-01T00:00:00+05:30")
    fake = FakeUnstop({("hackathons", "expired"): [[past, listing(2)]]})
    assert ids(ok(fake, "search_opportunities", status="closed", keyword="ai")) == [1]
    result = call(fake, "search_opportunities", status="closed")
    assert result.is_error and "needs a keyword" in result.content[0].text


def test_partial_results_carry_a_warning():
    fake = FakeUnstop({OPEN: [[listing(1)], 500]})
    assert "hackathons" in ok(fake, "search_opportunities")["warning"]


def test_closing_soon_looks_past_page_one():
    fake = FakeUnstop({
        OPEN: [[listing(1, ends="2027-03-01T00:00:00+05:30")], [listing(2, ends="2026-12-31T00:00:00+05:30")]],
        ("competitions", "open"): [[listing(3, ends="2026-12-30T00:00:00+05:30")]],
    })
    assert ids(ok(fake, "closing_soon", days=3)) == [3, 2]


def test_get_opportunity():
    fake = FakeUnstop(details={7: listing(7, details="<p>Hello</p>")})
    assert ok(fake, "get_opportunity", id_or_url="https://unstop.com/hackathons/x-7")["description"] == "Hello"
    assert "no public listing" in call(fake, "get_opportunity", id_or_url=8).content[0].text
    fake.requests.clear()
    assert call(fake, "get_opportunity", id_or_url="https://evil.com/x-7").is_error
    assert not fake.requests


def test_bad_arguments_never_reach_unstop():
    fake = FakeUnstop()
    assert call(fake, "search_opportunities", kind="banana").is_error
    assert call(fake, "search_opportunities", status="banana").is_error
    assert call(fake, "closing_soon", days=0).is_error
    assert not fake.requests


def test_match_me_without_profile_gives_template(profile):
    fake = FakeUnstop()
    result = ok(fake, "match_me")
    assert result["path"] == str(profile) and result["template"]["skills"]
    assert not profile.exists() and not fake.requests


def test_match_me_ranks_and_keeps_profile_private(profile):
    profile.write_text(json.dumps({"skills": ["Python"], "interests": ["zebra"], "level": "student", "city": "Secretville"}))
    fake = FakeUnstop({OPEN: [[
        listing(1, "Other", region="offline", eligibility=rules()),
        listing(2, "Zebra", eligibility=rules()),
        listing(3, eligibility=rules(sector=["corporates"])),
        listing(4, skills=["Dance"]),
    ]]})
    result = ok(fake, "match_me", kinds=["hackathons"])
    assert ids(result) == [2, 1]
    assert result["left_out_as_ineligible"] == 1
    sent = " ".join(str(r.url) for r in fake.requests).lower()
    assert not any(word in sent for word in ("python", "zebra", "secretville", "student"))


def test_listing_in_two_categories_appears_once():
    fake = FakeUnstop({OPEN: [[listing(1)]], ("competitions", "open"): [[listing(1), listing(2)]]})
    assert sorted(ids(ok(fake, "closing_soon", days=30))) == [1, 2]


def test_version_flag_prints_and_exits(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["unstop-mcp", "--version"])
    main()
    assert capsys.readouterr().out.startswith("unstop-mcp ")
