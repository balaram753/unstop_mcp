import json

import pytest
from helpers import NOW, listing, rules

from unstop_mcp.matching import TEMPLATE, ProfileError, check_eligibility, has_words, load_profile, same_skill, score
from unstop_mcp.models import normalise

ME = {**TEMPLATE, "skills": ["Python", "SQL"], "interests": ["ai"], "city": "Bangalore"}


@pytest.mark.parametrize("mine,theirs,same", [("Python", "Python Programming", True), ("Java", "JavaScript", False), ("C", "C++", False), ("C++", "c++", True), ("C#", "C", False), ("Node.js", "node.js", True), ("", "C", False)])
def test_same_skill(mine, theirs, same):
    assert same_skill(mine, theirs) is same


@pytest.mark.parametrize("text,phrase,hit", [("Email campaign", "ai", False), ("Innov-AI-thon", "ai", True), ("Winter Data Science", "data sci", False), ("Winter Data Science", "scien data", True), ("x", "", False)])
def test_has_words(text, phrase, hit):
    assert has_words(text, phrase) is hit


@pytest.mark.parametrize("changes,me,verdict", [
    ({}, {}, "yes"),
    ({"sector": ["corporates"]}, {}, "no"),
    ({"studentPassoutYearsSelected": [2027]}, {}, "no"),
    ({"studentPassoutYearsSelected": [2028]}, {}, "yes"),
    ({"studentPassoutYearsSelected": ["2028"]}, {}, "yes"),
    ({"studentPassoutYearsSelected": [2027]}, {"graduation_year": None}, "unknown"),
    ({"fresherPassoutYearsSelected": [2026]}, {}, "yes"),
    ({"bSchools": [{"course": "mba1", "passoutYear": ["all"]}]}, {}, "unknown"),
    ({"engineering": ["allCourses", {"course": "btech", "passoutYear": ["all"]}]}, {"course": "B.Tech"}, "yes"),
    ({"engineering": [{"course": "btech", "passoutYear": [2027]}]}, {}, "unknown"),
    ({"engineering": ["allCourses"]}, {"course": None}, "unknown"),
    ({}, {"level": None}, "unknown"),
])
def test_eligibility(changes, me, verdict):
    assert check_eligibility(rules(**changes), {**ME, **me})[0] == verdict


def test_missing_eligibility_is_unknown():
    assert check_eligibility({}, ME)[0] == "unknown"


def test_score_adds_up_with_reasons():
    item = normalise(listing(skills=["Python", "SQL", "Excel"], eligibility=rules()), NOW)
    result = score(item, ME)
    assert result["score"] == 35 + 20 + 20 + 10
    assert result["eligible"] == "yes"
    assert result["reasons"][0] == "Skills: Python, SQL"


def test_location_points():
    away = normalise(listing(region="offline", locations=[{"city": "Pune"}]), NOW)
    home = normalise(listing(region="offline", locations=[{"city": "Bengaluru"}]), NOW)
    assert score(home, ME)["score"] - score(away, ME)["score"] == 20
    assert score(away, {**ME, "open_to_travel": True})["score"] - score(away, ME)["score"] == 10


def test_irrelevant_listing_is_dropped():
    assert score(normalise(listing(title="Dance Off", skills=["Dancing"]), NOW), ME) is None


def test_template_is_valid_and_bom_is_accepted(tmp_path):
    path = tmp_path / "p.json"
    path.write_text(json.dumps(TEMPLATE), encoding="utf-8-sig")
    assert load_profile(path)["skills"] == TEMPLATE["skills"]


@pytest.mark.parametrize("text", ["{", "[]", "{}", '{"skills": "python"}', '{"skills": ["a"], "level": "wizard"}', '{"skills": ["a"], "types": ["x"]}', '{"skills": ["a"], "graduation_year": "2028"}', '{"skills": ["a"], "city": 4}'])
def test_broken_profiles_are_explained(tmp_path, text):
    path = tmp_path / "p.json"
    path.write_text(text)
    with pytest.raises(ProfileError):
        load_profile(path)


def test_several_tags_for_one_skill_count_once():
    one = normalise(listing(skills=["Python"]), NOW)
    many = normalise(listing(skills=["Python", "Pandas (Python)", "Python Programming"]), NOW)
    assert score(one, ME)["score"] == score(many, ME)["score"]
