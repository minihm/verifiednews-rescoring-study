"""Blinded human-audit sheet (brief amendment 1, item 1).

Shows the claim, its report date and the adjudicator's cited verdict. It carries no stratum,
no week-one tier, no Sonar verdict and no model name, and a blank column for the auditor.
"""

import csv

FIELDS = ["audit_id", "claim", "report_date", "adjudicated_label", "explanation", "citations", "auditor_label", "auditor_note"]


def write_sheet(path, rows: list[dict]) -> None:
    """rows: [{"audit_id", "claim", "report_date", "label", "explanation", "citations": [{url, publisher, published_date, stance}]}]."""
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            cites = " || ".join(f"{c.get('publisher') or ''} ({c.get('published_date') or 'undated'}, {c.get('stance') or ''}): {c.get('url') or ''}"
                                for c in (r.get("citations") or []))
            w.writerow(dict(audit_id=r["audit_id"], claim=r["claim"], report_date=r["report_date"],
                            adjudicated_label=r["label"], explanation=r["explanation"], citations=cites,
                            auditor_label="", auditor_note=""))


FORBIDDEN_TERMS = ("V1", "V2", "V4", "stratum", "strata", "Sonar", "Opus", "Claude", "Anthropic", "Perplexity", "mechanical", "tier", "week-one")
