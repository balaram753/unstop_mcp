import pytest
from helpers import NOW, listing

from unstop_mcp.models import normalise, normalise_details, parse_id, public, strip_html


@pytest.mark.parametrize("job_type,mode", [("wfh", "online"), ("in_office", "offline"), ("on_field", "offline"), ("hybrid", "hybrid"), (None, "unknown")])
def test_job_mode_ignores_misleading_region(job_type, mode):
    raw = listing(type="jobs", subtype="internships", region="online", jobDetail={"type": job_type})
    item = normalise(raw, NOW)
    assert (item["kind"], item["mode"]) == ("internships", mode)


def test_event_mode_uses_region():
    assert normalise(listing(region="offline"), NOW)["mode"] == "offline"


def test_cities_from_every_source_without_duplicates_or_blanks():
    raw = listing(
        address_with_country_logo={"city": None},
        locations=[{"city": "Bangalore"}, {"city": ""}],
        jobDetail={"locations": ["Bangalore", "Bangalore Urban", "Pune"]},
    )
    assert normalise(raw, NOW)["cities"] == ["Bangalore", "Pune"]


@pytest.mark.parametrize("ends,state", [("2026-12-29T12:00:01+05:30", "open"), ("2026-12-29T11:59:59+05:30", "closed"), ("2026-12-29T06:31:00+00:00", "open"), ("2026-12-29T12:30:00", "open"), (None, "unknown"), ("garbage", "unknown")])
def test_registration_follows_deadline_not_live_status(ends, state):
    assert normalise(listing(ends=ends), NOW)["registration"] == state


def test_registration_flag_off_is_noted():
    assert "Check the listing page" in normalise(listing(regn_open=0), NOW)["note"]
    assert "another website" in normalise_details(listing(regn_open=0, regn_url="https://jobs.example/1"), NOW)["note"]
    assert normalise_details(listing(regn_open=0, regn_url="https://jobs.example/1"), NOW)["apply_url"] == "https://jobs.example/1"
    assert "note" not in normalise(listing(), NOW)


def test_prizes_never_mix_currencies():
    prizes = [{"cash": 100, "currencyCode": "INR"}, {"cash": 50, "currencyCode": "INR"}, {"cash": 9, "currencyCode": "USD"}, {"cash": None}]
    assert normalise(listing(prizes=prizes), NOW)["listed_prize_value"] == {"INR": 150, "USD": 9}


def test_entry_fee_and_pay():
    assert normalise(listing(payment_services=[{"amount": 500}]), NOW)["entry_fee"] == [500]
    job = {"paid_unpaid": "paid", "show_salary": 1, "min_salary": 5, "max_salary": 9, "currency": "fa-rupee", "pay_in": "monthly"}
    assert normalise(listing(type="jobs", jobDetail=job), NOW)["pay"] == {"type": "paid", "min": 5, "max": 9, "currency": "INR", "period": "monthly"}
    assert normalise(listing(type="jobs", jobDetail={**job, "not_disclosed": True}), NOW)["pay"] == {"type": "not disclosed"}
    assert "description" in normalise(listing(type="jobs", job_detail={"paid_unpaid": "paid", "show_salary": 1}), NOW)["pay"]["type"]
    assert normalise(listing(type="jobs", jobDetail={"not_disclosed": True}), NOW)["pay"] == {"type": "not disclosed"}
    assert normalise(listing(type="scholarships", jobDetail=job), NOW)["pay"] is None


def test_sparse_record_does_not_crash():
    assert public(normalise({"id": 5}, NOW))["id"] == 5


def test_detail_shape_uses_its_own_field_names():
    raw = listing(type="jobs", details="<p>Hi &amp; <b>welcome</b></p><script>bad()</script>")
    raw["skills"] = raw.pop("required_skills")
    raw["job_detail"] = {"type": "in_office", "locations": ["Pune"]}
    raw["rounds"] = [{"is_hidden": 1, "details": [{"title": "Secret"}]}, {"details": [{"title": "Final"}]}]
    item = normalise_details(raw, NOW)
    assert (item["skills"], item["mode"], item["cities"]) == (["Python"], "offline", ["Pune"])
    assert item["description"] == "Hi & welcome"
    assert item["rounds"] == [{"title": "Final"}]
    assert not [k for k in item if k.startswith("_")]


def test_strip_html_reports_cut():
    assert strip_html("<li>one</li><li>two</li>", 50) == ("- one\n- two", False)
    assert strip_html("abcdef", 3) == ("abc…", True)
    assert strip_html(None, 3) == ("", False)


@pytest.mark.parametrize("value", [42, "42", " 42 ", "https://unstop.com/hackathons/a-2027-b-42", "unstop.com/jobs/x-42/?ref=1#top"])
def test_parse_id(value):
    assert parse_id(value) == 42


@pytest.mark.parametrize("value", ["", "hello", "https://evil.com/x-42", "https://unstop.com.evil.com/x-42", "https://unstop.com/o/Rnd8Okz", "-4"])
def test_parse_id_refuses(value):
    with pytest.raises(ValueError):
        parse_id(value)


def test_repeated_skill_tags_are_listed_once():
    assert normalise(listing(skills=["ML", "Python", "ML"]), NOW)["skills"] == ["ML", "Python"]
