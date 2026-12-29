"""Score listings against a profile that stays on this computer."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .models import KINDS, city_key

LEVELS = {"school": "school", "student": "students", "fresher": "fresher", "professional": "corporates"}
RULE_KEYS = {"fresher": "fresherEligibility", "professional": "professionalEligibility"}
YEAR_KEYS = {"student": "studentPassoutYearsSelected", "fresher": "fresherPassoutYearsSelected"}
COURSE_GROUPS = ("engineering", "bSchools", "arts", "medicine", "law")
TEMPLATE = {
    "level": "student",
    "graduation_year": 2028,
    "course": "btech",
    "skills": ["Python", "Machine Learning"],
    "interests": ["ai", "cybersecurity"],
    "city": "Pune",
    "open_to_travel": False,
    "types": ["hackathons", "internships"],
}


class ProfileError(Exception):
    pass


def profile_path() -> Path:
    override = os.environ.get("UNSTOP_PROFILE")
    return Path(override).expanduser() if override else Path.home() / ".unstop-mcp" / "profile.json"


def load_profile(path: Path) -> dict:
    try:
        profile = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise ProfileError("There is no profile yet.") from None
    except (OSError, ValueError) as error:
        raise ProfileError(f"The profile could not be read: {error}") from None
    if not isinstance(profile, dict):
        raise ProfileError("The profile must be a JSON object.")
    for key in ("skills", "interests", "types"):
        value = profile.setdefault(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
            raise ProfileError(f'"{key}" must be a list of words, such as ["one", "two"].')
    if not profile["skills"] and not profile["interests"]:
        raise ProfileError('Add at least one entry to "skills" or "interests".')
    if profile.get("level") not in (None, *LEVELS):
        raise ProfileError(f'"level" must be one of: {", ".join(LEVELS)}.')
    if bad := [t for t in profile["types"] if t not in KINDS]:
        raise ProfileError(f'Unknown "types" {bad}. Use: {", ".join(KINDS)}.')
    year = profile.get("graduation_year")
    if year is not None and (isinstance(year, bool) or not isinstance(year, int)):
        raise ProfileError('"graduation_year" must be a number, such as 2028.')
    for key in ("city", "course"):
        if not isinstance(profile.get(key) or "", str):
            raise ProfileError(f'"{key}" must be text.')
    return profile


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+(?:\.[a-z0-9]+)*[+#]*", text.lower()))


def same_skill(mine: str, theirs: str) -> bool:
    """Whole-word match either way: "Python" fits "Python Programming", "Java" never fits "JavaScript"."""
    a, b = _tokens(mine), _tokens(theirs)
    return bool(a and b) and (a <= b or b <= a)


def has_words(text: str, phrase: str) -> bool:
    """Every word of `phrase` is in `text`. Words over three letters may match as a prefix."""
    words, wanted = _tokens(text), _tokens(phrase)
    return bool(wanted) and all(
        w in words or (len(w) > 3 and any(have.startswith(w) for have in words)) for w in wanted
    )


def check_eligibility(rules: dict, profile: dict) -> tuple[str, list[str]]:
    """Return "yes", "no" or "unknown" with reasons. "no" only on a clear mismatch."""
    level, year = profile.get("level"), profile.get("graduation_year")
    if not rules:
        return "unknown", ["Eligibility is not stated in the data, so check the page"]
    if not level:
        return "unknown", ["Eligibility was not checked: the profile has no level"]
    sectors = rules.get("sector") or []
    if sectors and LEVELS[level] not in sectors:
        return "no", [f"Not open to a {level}"]
    years = [str(y) for y in rules.get(YEAR_KEYS.get(level, "")) or []]
    limited = bool(years) and "all" not in years
    if limited and year is not None and str(year) not in years:
        return "no", [f"Only for graduation years {', '.join(years)}"]
    unsure = [] if not limited or year is not None else [f"Only for graduation years {', '.join(years)}"]
    own_rules = rules.get(RULE_KEYS.get(level, "")) or rules
    groups = [own_rules.get(g) or [] for g in COURSE_GROUPS]
    course = (profile.get("course") or "").lower().replace(".", "").replace(" ", "")
    if any(groups):
        listed = [e for group in groups for e in group if isinstance(e, dict)]
        mine = [e for e in listed if str(e.get("course", "")).lower() == course]
        if not course:
            unsure.append("Limited to some courses: the profile has no course")
        elif not mine:
            unsure.append(f"'{profile['course']}' is not among the listed courses, so check the page")
        else:
            allowed = {str(y) for e in mine for y in e.get("passoutYear") or ["all"]}
            if "all" not in allowed and str(year) not in allowed:
                unsure.append(f"That course is listed for graduation years {', '.join(sorted(allowed))}")
    if unsure:
        return "unknown", unsure
    return "yes", [f"Open to a {level}" + (f" graduating in {year}" if limited else "")]


def _location(item: dict, profile: dict) -> tuple[int, str]:
    if item["mode"] == "online":
        return 20, "Online"
    if not item["cities"]:
        return 0, f"{item['mode'].capitalize()}, city not stated"
    where = ", ".join(item["cities"][:3])
    if profile.get("city") and city_key(profile["city"]) in {city_key(c) for c in item["cities"]}:
        return 20, f"In your city ({where})"
    if profile.get("open_to_travel") is True:
        return 10, f"In {where}, and you are open to travel"
    return 0, f"In {where}"


def score(item: dict, profile: dict) -> dict | None:
    """Return score and reasons, or None when nothing relevant matches."""
    # Count the user's skills, so several tags for one skill do not inflate the score.
    skills = [mine for mine in dict.fromkeys(profile["skills"]) if any(same_skill(mine, s) for s in item["skills"])]
    topic = " ".join([item["title"], *item["_functions"], *item["skills"]])
    interests = [i for i in profile["interests"] if has_words(topic, i)]
    if not skills and not interests:
        return None
    verdict, notes = check_eligibility(item["_eligibility"], profile)
    place, place_note = _location(item, profile)
    points = (0, 20, 35, 50)[min(len(skills), 3)] + (20 if interests else 0) + place + (10 if verdict == "yes" else 0)
    reasons = []
    if skills:
        reasons.append(f"Skills: {', '.join(skills)}")
    if interests:
        reasons.append(f"Interests: {', '.join(interests)}")
    return {"score": points, "eligible": verdict, "reasons": [*reasons, place_note, *notes]}
