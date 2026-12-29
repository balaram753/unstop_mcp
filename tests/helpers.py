import json
from datetime import datetime

import httpx2

from unstop_mcp.client import UnstopClient

NOW = datetime.fromisoformat("2026-12-29T12:00:00+05:30")


def rules(**changes):
    base = {
        "sector": ["students"], "engineering": [], "bSchools": [], "arts": [], "medicine": [], "law": [],
        "others": ["all"], "studentPassoutYearsSelected": ["all"], "fresherPassoutYearsSelected": ["all"],
        "professionalEligibility": None, "fresherEligibility": None,
    }
    return {**base, **changes}


def listing(id=1, title="AI Hack", ends="2027-01-10T23:00:00+05:30", skills=("Python",), eligibility=None, **changes):
    """A search result in Unstop's own shape."""
    raw = {
        "id": id, "title": title, "type": "hackathons", "subtype": "online_coding_challenge", "regn_open": 1,
        "region": "online", "status": "LIVE", "organisation": {"name": "Acme"}, "prizes": [], "locations": [],
        "seo_url": f"https://unstop.com/hackathons/x-{id}", "payment_services": [], "workfunction": [],
        "address_with_country_logo": {"city": ""}, "filters": [{"type": "eligible", "name": "Undergraduate"}],
        "required_skills": [{"skill_name": s} for s in skills],
        "regnRequirements": {
            "end_regn_dt": ends, "min_team_size": 1, "max_team_size": 4,
            "eligibility": json.dumps(eligibility) if eligibility else None,
        },
    }
    return {**raw, **changes}


class FakeUnstop:
    """Serves pages keyed by (kind, status); a page may be a list of items or an HTTP status to fail with."""

    def __init__(self, pages=None, details=None):
        self.pages, self.detail, self.requests, self.time = pages or {}, details or {}, [], 0.0

    def __call__(self, request):
        self.requests.append(request)
        query = request.url.params
        if "competition/" in request.url.path:
            found = self.detail.get(int(request.url.path.rsplit("/", 1)[1]))
            return httpx2.Response(200, json={"data": {"status": bool(found), "competition": found}})
        pages = self.pages.get((query["opportunity"], query["oppstatus"]), [[]])
        page = pages[int(query["page"]) - 1]
        if isinstance(page, int):
            return httpx2.Response(page)
        total = sum(len(p) for p in pages if isinstance(p, list))
        return httpx2.Response(200, json={"data": {"data": page, "last_page": len(pages), "total": total}})

    def client(self):
        return UnstopClient(httpx2.MockTransport(self), clock=lambda: self.time, retry_delays=(0,))
