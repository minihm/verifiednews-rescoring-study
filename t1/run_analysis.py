#!/usr/bin/env python3
"""Module 8: frozen analysis, per specs/08-analysis.md. No API calls."""

import csv
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import t1.analysis as A  # noqa: E402
from t1.common import ADJ_OUT, AUDIT_RESULT, SELECTION, SONAR_OUT, STRATA, STUDY, load_sample, open_db, read_jsonl  # noqa: E402
from t1.dates import resolve_citation_dates  # noqa: E402

RESULTS_CSV = STUDY / "results" / "claims_labeled.csv"
REPORT = STUDY / "docs" / "RESULTS.md"
FLOOR = 20


def srq_for(ids: list[int]) -> dict[int, dict]:
    db = open_db()
    q = ",".join("?" * len(ids))
    base = {r["id"]: r for r in db.execute(f"SELECT id, srq_composite, srq_factuality_avg, srq_bias_diversity, srq_source_count FROM claims WHERE id IN ({q})", ids)}
    doms = {}
    for r in db.execute(f"SELECT claim_id, COUNT(DISTINCT source_domain) n FROM claim_sources WHERE claim_id IN ({q}) GROUP BY claim_id", ids):
        doms[r["claim_id"]] = r["n"]
    db.close()
    return {i: dict(composite=b["srq_composite"], factuality=b["srq_factuality_avg"], bias_diversity=b["srq_bias_diversity"],
                    coverage_volume=min((b["srq_source_count"] or 0) / 10, 1.0), independence=min(doms.get(i, 0) / 6, 1.0))
            for i, b in base.items()}


def build() -> list[dict]:
    sample = load_sample()
    sonar = {x["claim_id"]: x for x in read_jsonl(SONAR_OUT)}
    with open(SELECTION) as f:
        sel = {int(r["claim_id"]) for r in csv.DictReader(f)}
    adj = {x["claim_id"]: x for x in read_jsonl(ADJ_OUT)}
    srq = srq_for([r["claim_id"] for r in sample])
    recs = []
    for r in sample:
        a = adj.get(r["claim_id"]) or {}
        p = a.get("parsed") or {}
        cites = resolve_citation_dates(p.get("citations"), a.get("raw"), date.fromisoformat(a["submitted_at"][:10])) if a.get("submitted_at") else []
        recs.append(dict(claim_id=r["claim_id"], stratum=r["stratum"], cluster_id=r["cluster_id"], extracted_at=r["extracted_at"],
                         agrees=sonar[r["claim_id"]]["agrees"], selected=r["claim_id"] in sel and bool(p),
                         label=p.get("label"), malformed=bool(p.get("malformed")), citations=cites,
                         submitted_at=a.get("submitted_at"), srq=srq[r["claim_id"]]))
    return recs


def fmt(x, pct=True):
    return "n/a" if x is None else (f"{100 * x:.1f}%" if pct else f"{x:.3f}")


def main() -> int:
    if not AUDIT_RESULT.exists() or "**PASS" not in AUDIT_RESULT.read_text():
        print("REFUSED: the human audit has not passed (docs/AUDIT_RESULT.md)")
        return 11
    recs = build()
    R, R2 = A.stratum_rates(recs), A.stratum_rates(recs, secondary=True)
    d1, d2 = A.difference(recs, "V1", "V2_sonar"), A.difference(recs, "V2_sonar", "V2_mechanical")
    h4 = A.h4(recs)
    ages = A.by_age(recs)
    t_with, t_without = A.failure_timing(recs, True), A.failure_timing(recs, False)
    w = A.weights(recs)
    # Interpretable floor (spec 08, stop condition): a stratum needs 20 or more resolved, adjudicated claims
    resolved = {s: sum(1 for r in recs if r["stratum"] == s and r["selected"] and A.outcome(s, r["label"]) in ("held", "not_held")) for s in STRATA}
    below = {s for s, n in resolved.items() if n < FLOOR}
    def gated(verdict: str, strata: tuple) -> str:
        hit = [s for s in strata if s in below]
        return f"not applied: {', '.join(hit)} below the {FLOOR}-claim floor (computed value shown)" if hit else verdict
    RESULTS_CSV.parent.mkdir(exist_ok=True)
    with open(RESULTS_CSV, "w", newline="") as f:
        cw = csv.writer(f)
        cw.writerow(["claim_id", "stratum", "agrees", "adjudicated_with_valid_label", "weight", "label", "outcome", "age_days"])
        for r in recs:
            cw.writerow([r["claim_id"], r["stratum"], r["agrees"], r["selected"], round(w[r["claim_id"]], 4), r["label"] or "",
                         A.outcome(r["stratum"], r["label"]) or "", A.age_days(r) if r["selected"] else ""])
    L = ["# Results", "", "*Produced by `t1/run_analysis.py` with the frozen analysis (`docs/FREEZE.md`).*", "",
         "Resolved, adjudicated claims per stratum: " + ", ".join(f"{s} {resolved[s]}" for s in STRATA)
         + (f". **Below the {FLOOR}-claim floor: {', '.join(sorted(below))}.**" if below else "."), "",
         "## Hold-up by stratum", "",
         "| Stratum | Hold-up | 95% CI (cluster bootstrap) | 95% CI (FPC) | Secondary (PARTLY counted as held) | Adjudicated with a valid label | UNRESOLVABLE | PARTLY | MALFORMED |",
         "|---|---|---|---|---|---|---|---|---|"]
    for s in STRATA:
        x = R[s]
        L.append(f"| {s} | {fmt(x['estimate'])} | {fmt(x['ci'][0])} to {fmt(x['ci'][1])} | {fmt(x['fpc_ci'][0])} to {fmt(x['fpc_ci'][1])} | "
                 f"{fmt(R2[s]['estimate'])} | {x['adjudicated']} | {x['unresolved']} | {x['partly']} | {x['malformed']} |")
    L += ["", "## Hypotheses (decision rules in `docs/BRIEF.md` amendment 1 item e, as narrowed by amendment 2)", "",
          f"- **H1** V1 minus V2_sonar: {fmt(d1['estimate'])} (95% CI {fmt(d1['ci'][0])} to {fmt(d1['ci'][1])}): **{gated(A.decide_difference(d1), ("V1", "V2_sonar"))}**.",
          f"- **H2** V2_sonar minus V2_mechanical: {fmt(d2['estimate'])} (95% CI {fmt(d2['ci'][0])} to {fmt(d2['ci'][1])}): **{gated(A.decide_difference(d2), ("V2_sonar", "V2_mechanical"))}**.",
          f"- **H3** V4 hold-up {fmt(R['V4']['estimate'])} (FPC 95% CI {fmt(R['V4']['fpc_ci'][0])} to {fmt(R['V4']['fpc_ci'][1])}), against 50%: **{gated(A.h3(R), ("V4",))}**.",
          f"- **H4** AUC composite minus coverage volume, V2_mechanical: {fmt(h4['diff']['estimate'], False)} "
          f"(95% CI {fmt(h4['diff']['ci'][0], False)} to {fmt(h4['diff']['ci'][1], False)}): **{gated(h4["verdict"], ("V2_mechanical",))}**. "
          "AUCs: " + ", ".join(f"{k} {fmt(v, False)}" for k, v in h4["aucs"].items()) + ".", "",
          "## Hold-up by age at T1 (descriptive; feeds decision 3)", "", "| Group | Age band (days) | Adjudicated | Hold-up | 95% CI |", "|---|---|---|---|---|"]
    for (g, band), v in ages.items():
        L.append(f"| {g} | {band} | {v['n_adjudicated']} | {fmt(v['estimate'])} | {fmt(v['ci'][0])} to {fmt(v['ci'][1])} |")
    L += ["", "## Failure timing (taxonomy b; amendment 3 sensitivity)", "",
          f"- With page_age dates: {', '.join(f'{k} {fmt(v)}' for k, v in t_with['shares'].items()) or 'no failures'}.",
          f"- With page_age-only dates treated as undated: {', '.join(f'{k} {fmt(v)}' for k, v in t_without['shares'].items()) or 'no failures'}.",
          f"- Routing: **{A.routing(t_with, t_without)}**.", ""]
    REPORT.write_text("\n".join(L))
    print("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
