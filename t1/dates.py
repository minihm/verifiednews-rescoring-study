"""Citation publication dates, with the page_age fallback adopted in docs/BRIEF.md amendment 3.

A citation's date is the adjudicator's `published_date` when it gives a YYYY-MM-DD value
(date_source "model"). Otherwise it is the `page_age` that the same URL carried in that
adjudication's own web_search results, converted against the batch submission date
(date_source "page_age"). Otherwise it is undated (date_source None). page_age can be a
last-modified age rather than a publication age, so analyses that use dates report a
sensitivity version with page_age dates treated as undated.
"""

import re
from datetime import date, datetime, timedelta

_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_REL = re.compile(r"^(\d+)\s+(hour|day|week|month|year)s?\s+ago$", re.I)
_DAYS = {"hour": 0, "day": 1, "week": 7, "month": 30, "year": 365}


def page_age_to_date(page_age: str, asof: date) -> date | None:
    """'180 days ago' -> asof minus 180 days. Absolute dates are parsed; anything else returns None."""
    s = (page_age or "").strip()
    m = _REL.match(s)
    if m:
        return asof - timedelta(days=int(m.group(1)) * _DAYS[m.group(2).lower()])
    for fmt in ("%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%d %B %Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def search_page_ages(raw_messages: list[dict]) -> dict[str, str]:
    """URL -> page_age from every web_search_tool_result block in an adjudication's responses."""
    ages = {}
    for m in raw_messages or []:
        for b in m.get("content", []):
            if b.get("type") == "web_search_tool_result" and isinstance(b.get("content"), list):
                for x in b["content"]:
                    if x.get("url") and x.get("page_age"):
                        ages.setdefault(x["url"], x["page_age"])
    return ages


def resolve_citation_dates(citations: list[dict], raw_messages: list[dict], submitted: date) -> list[dict]:
    """Return copies of the citations with `date_resolved` (YYYY-MM-DD or None) and `date_source`."""
    ages = search_page_ages(raw_messages)
    out = []
    for c in citations or []:
        c = dict(c or {})
        pd = str(c.get("published_date") or "")
        if _ISO.match(pd):
            c["date_resolved"], c["date_source"] = pd, "model"
        else:
            d = page_age_to_date(ages.get(c.get("url") or "", ""), submitted)
            c["date_resolved"], c["date_source"] = (d.isoformat(), "page_age") if d else (None, None)
        out.append(c)
    return out
