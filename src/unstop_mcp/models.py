"""Turn Unstop's raw listing and detail records into one small, consistent shape."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlparse

IST = timezone(timedelta(hours=5, minutes=30))
KINDS = ("hackathons", "competitions", "jobs", "internships", "scholarships")
JOB_MODES = {"wfh": "online", "in_office": "offline", "on_field": "offline", "hybrid": "hybrid"}
CURRENCIES = {"fa-rupee": "INR", "fa-inr": "INR", "fa-dollar": "USD", "fa-usd": "USD"}
CITY_ALIASES = {
    "bangalore": "bengaluru",
    "bangalore urban": "bengaluru",
    "new delhi": "delhi",
    "bombay": "mumbai",
    "gurgaon": "gurugram",
    "madras": "chennai",
    "calcutta": "kolkata",
}


class _Text(HTMLParser):
    BREAKS = {"p", "br", "li", "div", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in self.BREAKS:
            self.parts.append("\n- " if tag == "li" else "\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.parts.append(data)


def strip_html(text: str | None, limit: int) -> tuple[str, bool]:
    """Return plain text and whether it was cut to `limit` characters."""
    parser = _Text()
    parser.feed(text or "")
    parser.close()
    lines = (re.sub(r"\s+", " ", line).strip() for line in "".join(parser.parts).split("\n"))
    plain = "\n".join(line for line in lines if line and line != "-")
    if len(plain) <= limit:
        return plain, False
    return plain[:limit].rstrip() + "…", True


_FEE = re.compile(r"\bfees?\b|\bcharges?\b", re.I)
_PAY = re.compile(r"\b(?:pay|paying|payable|payment)\b", re.I)
_FREE = re.compile(
    r"\bno\b[\w\s/-]{0,30}\bfees?\b|\bfees?\b\W*(?:is\s+|are\s+)?(?:completely\s+|absolutely\s+)?"
    r"(?:free|none|nil|no\b|not\s+(?:applicable|required|charged)|waived|zero|(?:₹|rs\.?|inr)?\s*0+(?![\d,.]*[1-9]))",
    re.I,
)
_MONEY = re.compile(
    r"(?:₹|\$|€|\brs\b\.?|\binr\b|\busd\b)\W{0,3}(?=[\d,.]*[1-9])\d|\b(?=\d*[1-9])\d[\d,]*\s*(?:/-|inr\b|rs\b|rupees\b|usd\b)",
    re.I,
)
_FEE_AMOUNT = re.compile(r"\bfees?\s*[:=-]\s*[1-9]\d*\b", re.I)
_OTHER_FEE = re.compile(r"\bfees?\s+waiver|\b(?:transaction(?:al)?|commission|tuition|subscription|processing)\b[\w\s]{0,20}\bfees?\b", re.I)
_DUE = re.compile(r"\b(?:pay|applicable|mandatory|required|must|non-refundable|nominal|minimal)\b", re.I)


def find_fee(html: str | None) -> str | None:
    """Return the line of a description that mentions a fee to pay, if there is one."""
    lines = strip_html(html, 10**6)[0].split("\n")
    for number, line in enumerate(lines):
        fee = _FEE.search(line)
        if not fee and not (_PAY.search(line) and _MONEY.search(line)):
            continue
        if fee and len(line.split()) <= 6 and not _MONEY.search(line):
            # A heading such as "Registration Fee:" has its amount on the next lines.
            line = " ".join([line, *lines[number + 1 : number + 3]])
        # "No fee for round 1" must not hide a fee for round 2, so judge each sentence.
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z])", line)
        line = " ".join(part for part in parts if not _FREE.search(part) and not _OTHER_FEE.search(part))
        fee = _FEE.search(line)
        if not fee and not _PAY.search(line):
            continue
        if _MONEY.search(line) or _FEE_AMOUNT.search(line) or (fee and _DUE.search(line)):
            start = max(0, (_FEE.search(line) or _PAY.search(line)).start() - 80)
            return line[start : start + 200].strip()
    return None


def parse_id(value: int | str) -> int:
    """Accept a numeric ID or a full unstop.com listing URL."""
    text = str(value).strip()
    if text.isascii() and text.isdigit():
        return int(text)
    url = urlparse(text if "://" in text else f"https://{text}")
    if url.hostname in ("unstop.com", "www.unstop.com"):
        found = re.search(r"-(\d+)/?$", url.path)
        if found:
            return int(found.group(1))
        raise ValueError("That Unstop link has no listing ID. Use the full link, which ends in a number.")
    raise ValueError("Give a numeric Unstop ID or a full unstop.com listing link.")


def parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=IST)


def city_key(name: str) -> str:
    key = " ".join(name.lower().split())
    return CITY_ALIASES.get(key, key)


def _kind(raw: dict) -> str:
    return "internships" if raw.get("subtype") == "internships" else raw.get("type") or "unknown"


def _job(raw: dict) -> dict:
    # Search results say jobDetail, detail records say job_detail.
    return raw.get("jobDetail") or raw.get("job_detail") or {}


def _mode(raw: dict, kind: str) -> str:
    # `region` says "online" on jobs and internships even when they are in-office.
    if kind in ("jobs", "internships"):
        return JOB_MODES.get(_job(raw).get("type"), "unknown")
    region = raw.get("region")
    return region if region in ("online", "offline", "hybrid") else "unknown"


def _cities(raw: dict) -> list[str]:
    places = [raw.get("address_with_country_logo") or {}, *(raw.get("locations") or [])]
    names = [p.get("city") for p in places if isinstance(p, dict)]
    names += [c for c in _job(raw).get("locations") or [] if isinstance(c, str)]
    unique = {city_key(n): n.strip() for n in reversed(names) if n and n.strip()}
    return list(reversed(unique.values()))


def _pay(raw: dict, kind: str) -> dict | None:
    job = _job(raw)
    if not job or kind not in ("jobs", "internships"):
        return None
    if job.get("paid_unpaid") == "unpaid":
        return {"type": "unpaid"}
    if job.get("not_disclosed"):
        return {"type": "not disclosed"}
    if "min_salary" not in job and "max_salary" not in job:
        # Unstop omits the amounts from detail records and some search results.
        return {"type": "not given here, check the description"}
    low, high = job.get("min_salary"), job.get("max_salary")
    if not job.get("show_salary") or not (low or high):
        return {"type": "not disclosed"}
    currency = job.get("currency")
    return {
        "type": "paid",
        "min": low,
        "max": high,
        "currency": CURRENCIES.get(currency, currency),
        "period": job.get("pay_in"),
    }


def _prizes(raw: dict) -> tuple[list[dict], dict[str, int]]:
    prizes, totals = [], {}
    for prize in raw.get("prizes") or []:
        cash, currency = prize.get("cash"), prize.get("currencyCode") or "unknown currency"
        other = strip_html(prize.get("others"), 200)[0]
        if cash:
            totals[currency] = totals.get(currency, 0) + cash
        if cash or other:
            entry = {"rank": prize.get("rank"), "value": cash, "currency": currency if cash else None, "other": other}
            prizes.append({k: v for k, v in entry.items() if v})
    return prizes, totals


def _eligibility(rules: dict) -> dict:
    value = rules.get("eligibility")
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            value = None
    return value if isinstance(value, dict) else {}


def normalise(raw: dict, now: datetime) -> dict:
    """Build the full internal record. Keys starting with "_" are not for output."""
    kind = _kind(raw)
    rules = raw.get("regnRequirements") or {}
    deadline = parse_time(rules.get("end_regn_dt") or raw.get("end_date"))
    prizes, totals = _prizes(raw)
    skills = raw.get("required_skills") or raw.get("skills") or []
    seconds_left = (deadline - now).total_seconds() if deadline else None
    item = {
        "id": raw["id"],
        "title": (raw.get("title") or "").strip(),
        "organiser": (raw.get("organisation") or {}).get("name"),
        "kind": kind,
        "mode": _mode(raw, kind),
        "cities": _cities(raw),
        "deadline": deadline.isoformat() if deadline else None,
        "days_left": round(seconds_left / 86400, 1) if seconds_left is not None and seconds_left > 0 else None,
        "registration": "unknown" if deadline is None else "open" if seconds_left > 0 else "closed",
        "team_size": None,
        "listed_prize_value": totals,
        "entry_fee": [f["amount"] for f in raw.get("payment_services") or [] if f.get("amount")],
        "pay": _pay(raw, kind),
        "skills": list(dict.fromkeys(name for s in skills if (name := s.get("skill_name") or s.get("skill")))),
        "who_can_apply": [f["name"] for f in raw.get("filters") or [] if f.get("type") == "eligible" and f.get("name")],
        "url": raw.get("seo_url") or f"https://unstop.com/{raw.get('public_url', '')}",
        "_details": raw.get("details"),
        "_deadline": deadline,
        "_functions": [w["name"] for w in raw.get("workfunction") or [] if w.get("name")],
        "_eligibility": _eligibility(rules),
        "_prizes": prizes,
    }
    if kind in ("hackathons", "competitions") and rules.get("max_team_size"):
        low, high = rules.get("min_team_size") or 1, rules["max_team_size"]
        item["team_size"] = str(low) if low == high else f"{low}-{high}"
    if raw.get("regn_open") == 0 and item["registration"] == "open":
        item["note"] = (
            "Apply on another website: see apply_url."
            if raw.get("regn_url")
            else "Unstop is not taking registrations for this directly. Check the listing page."
        )
    return item


def public(item: dict) -> dict:
    """Drop internal and empty fields, and warn about a fee that only the description mentions."""
    fee = None if item.get("entry_fee") else find_fee(item.get("_details"))
    if fee:
        item = {**item, "fee_warning": f"Not in the fee field, but the description says: {fee}"}
    return {k: v for k, v in item.items() if not k.startswith("_") and v not in (None, [], {}, "")}


def normalise_details(raw: dict, now: datetime) -> dict:
    item = normalise(raw, now)
    description, cut = strip_html(raw.get("details"), 4000)
    rounds = []
    for entry in raw.get("rounds") or []:
        if entry.get("is_hidden") or entry.get("is_inactive"):
            continue
        for part in entry.get("details") or []:
            stage = {
                "title": part.get("title"),
                "start": part.get("start_date"),
                "end": part.get("end_date"),
                "about": strip_html(part.get("display_text") or part.get("description"), 400)[0],
            }
            rounds.append({k: v for k, v in stage.items() if v})
    rule = item["_eligibility"]
    years = {
        "students": rule.get("studentPassoutYearsSelected"),
        "freshers": rule.get("fresherPassoutYearsSelected"),
    }
    return public(
        {
            **item,
            "apply_url": raw.get("regn_url"),
            "prizes": item["_prizes"][:15],
            "rounds": rounds[:15],
            "graduation_years": {k: v for k, v in years.items() if v and "all" not in v},
            "description": description,
            "description_truncated": cut or None,
        }
    )
