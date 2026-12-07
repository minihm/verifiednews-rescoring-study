#!/usr/bin/env python3
"""Module 7: blinded human audit of the adjudicator, per specs/07-human-audit.md.

  python t1/run_audit.py draw [--n 30|50]   writes labeling/audit_sheet.csv and the private key
  python t1/run_audit.py score              scores Min's labels against the adjudicator's
"""

import csv
import random
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from t1.analysis import outcome  # noqa: E402
from t1.audit_sheet import FORBIDDEN_TERMS, write_sheet  # noqa: E402
from t1.common import ADJ_OUT, AUDIT_KEY, AUDIT_RESULT, AUDIT_SEED, AUDIT_SHEET, claim_texts, load_sample, read_jsonl  # noqa: E402
from t1.dates import resolve_citation_dates  # noqa: E402

GATES = {30: 27, 50: 45}
import re  # noqa: E402
LEAK_RE = {t: re.compile(rf"(?<![A-Za-z0-9]){re.escape(t)}(?![A-Za-z0-9])", re.I) for t in FORBIDDEN_TERMS}


def redact(text: str, claim: str) -> str:
    """Replace stratum, tier, instrument and model terms in adjudicator-written fields with [redacted].
    Terms that occur in the claim text itself are left alone, because the claim is shown verbatim anyway."""
    for t, rx in LEAK_RE.items():
        if not rx.search(claim):
            text = rx.sub("[redacted]", text)
    return text


def draw(n: int) -> int:
    if AUDIT_SHEET.exists():
        print("REFUSED: audit sheet already drawn; it is never redrawn")
        return 6
    adj = [r for r in read_jsonl(ADJ_OUT) if r.get("parsed")]   # valid label only (t1/adjudicate.validate)
    ids = sorted(r["claim_id"] for r in adj)
    if len(ids) < n:
        print(f"REFUSED: only {len(ids)} adjudicated claims with a valid label, fewer than n = {n}")
        return 6
    pick = random.Random(AUDIT_SEED).sample(ids, n)
    byid = {r["claim_id"]: r for r in adj}
    dates = {r["claim_id"]: r["extracted_at"][:10] for r in load_sample()}
    texts = claim_texts(pick)
    rows, key = [], []
    for k, cid in enumerate(pick, 1):
        r = byid[cid]
        cites = resolve_citation_dates(r["parsed"].get("citations"), r.get("raw"), date.fromisoformat(r["submitted_at"][:10]))
        for c in cites:
            c["published_date"] = c.get("date_resolved")
        rows.append(dict(audit_id=f"A{k:03d}", claim=texts[cid], report_date=dates[cid], label=r["parsed"].get("label"),
                         explanation=redact(r["parsed"].get("explanation") or "", texts[cid]),
                         citations=[dict(c, publisher=redact(str(c.get("publisher") or ""), texts[cid])) for c in cites]))
        key.append(dict(audit_id=f"A{k:03d}", claim_id=cid, stratum=r["stratum"], adjudicated_label=r["parsed"].get("label")))
    leaks = [(row["audit_id"], t) for row in rows for t in FORBIDDEN_TERMS
             if LEAK_RE[t].search(row["explanation"]) or any(LEAK_RE[t].search(str(c.get("publisher") or "")) for c in row["citations"])]
    if leaks:   # cannot happen after redaction; checked before anything is written
        print(f"REFUSED: leak terms after redaction {leaks[:5]}; nothing written")
        return 7
    AUDIT_SHEET.parent.mkdir(exist_ok=True)
    write_sheet(AUDIT_SHEET, rows)
    AUDIT_KEY.parent.mkdir(parents=True, exist_ok=True)
    with open(AUDIT_KEY, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["audit_id", "claim_id", "stratum", "adjudicated_label"])
        w.writeheader()
        w.writerows(key)
    print(f"audit sheet written with {n} rows; redactions applied: {sum(row['explanation'].count('[redacted]') for row in rows)}")
    return 0


def score() -> int:
    with open(AUDIT_SHEET) as f:
        sheet = list(csv.DictReader(f))
    with open(AUDIT_KEY) as f:
        key = {r["audit_id"]: r for r in csv.DictReader(f)}
    labels = {"TRUE", "PARTLY", "FALSE", "UNRESOLVABLE"}
    blank = [r["audit_id"] for r in sheet if r["auditor_label"].strip().upper() not in labels]
    if blank:
        print(f"REFUSED: {len(blank)} rows lack a valid auditor_label: {blank[:10]}")
        return 8
    n = len(sheet)
    same_outcome = same_label = 0
    rows = []
    for r in sheet:
        k = key[r["audit_id"]]
        a, m = k["adjudicated_label"], r["auditor_label"].strip().upper()
        oa, om = outcome(k["stratum"], a), outcome(k["stratum"], m)
        same_outcome += oa == om
        same_label += a == m
        rows.append((r["audit_id"], k["stratum"], a, m, oa == om))
    gate = GATES[n]
    passed = same_outcome >= gate
    L = ["# Module 7: human audit result", "",
         f"**{'PASS' if passed else 'FAIL'}:** the adjudicator and Min agree on the hold-up outcome for {same_outcome} of {n} cases (gate {gate}). "
         f"Same exact label: {same_label} of {n}.", "",
         "| Audit ID | Stratum | Adjudicator | Min | Same outcome |", "|---|---|---|---|---|"]
    L += [f"| {a} | {s} | {x} | {y} | {'yes' if z else 'no'} |" for a, s, x, y, z in rows]
    AUDIT_RESULT.write_text("\n".join(L) + "\n")
    print(L[2])
    return 0 if passed else 9


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "draw":
        n = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 30
        assert n in GATES, "n must be 30 or 50"
        sys.exit(draw(n))
    if len(sys.argv) > 1 and sys.argv[1] == "score":
        sys.exit(score())
    print(__doc__)
