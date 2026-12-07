#!/usr/bin/env python3
"""Module 2: smoke pilot of the T1 procedure, per specs/02-smoke-pilot.md. Labels are discarded."""

import json
import random
import re
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

STUDY = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(STUDY))
sys.path.insert(0, str(STUDY / "probe"))
from adjudicator_probe import check_url, open_db  # noqa: E402
from t1.adjudicate import adjudicate_batch  # noqa: E402
from t1.audit_sheet import FORBIDDEN_TERMS, write_sheet  # noqa: E402
from t1.sonar import sonar_check  # noqa: E402
from t1.stance import agrees  # noqa: E402

PRODUCT = STUDY.parent / "verifiednews"
OUT = STUDY / "data" / "smoke_discarded"
REPORT = STUDY / "docs" / "SMOKE_PILOT.md"
EXCL = STUDY / "specs" / "exclusions.txt"
POP_CUTOFF = "2026-10-06T02:30:38Z"
SEED = 20261014
CAP = 4.00
PIECE_SPENT_BEFORE = 3.7030
STRATA = {
    "V1": "AND c.cvs_tier='V1'",
    "V2_sonar": "AND c.cvs_tier='V2' AND c.web_verified_at IS NOT NULL",
    "V2_mechanical": "AND c.cvs_tier='V2' AND c.web_verified_at IS NULL",
    "V4": "AND c.cvs_tier='V4'",
}
STOP = dict(adj_mean_usd=0.12, date_rate=0.75, unresolvable=5, fails=3)


def select(db) -> list[dict]:
    excl = {int(x) for x in EXCL.read_text().split() if x.isdigit()}
    rng = random.Random(SEED)
    used, picked = set(), []
    for name, cond in STRATA.items():
        rows = db.execute(f"""SELECT c.id, c.cluster_id FROM claims c WHERE c.pipeline_version IS NULL AND c.extracted_at <= ?
                              AND c.claim_type IN ('factual','attributional')
                              AND EXISTS (SELECT 1 FROM claim_sources s WHERE s.claim_id = c.id) {cond} ORDER BY c.id""",
                          (POP_CUTOFF,)).fetchall()
        rows = [r for r in rows if r["id"] not in excl]
        rng.shuffle(rows)
        k = 0
        for r in rows:
            if r["cluster_id"] in used:
                continue
            used.add(r["cluster_id"])
            c = dict(db.execute("SELECT id, claim_text, claim_type, cvs_tier, extracted_at, web_verify_result FROM claims WHERE id = ?",
                                (r["id"],)).fetchone())
            c["stratum"] = name
            picked.append(c)
            k += 1
            if k == 5:
                break
    assert len(picked) == 20, len(picked)
    with open(EXCL, "a") as f:
        f.write("# module 2 smoke pilot (20)\n" + "\n".join(str(c["id"]) for c in picked) + "\n")
    return picked


def main() -> None:
    t_start = time.time()
    status_before = subprocess.run(["git", "-C", str(PRODUCT), "status", "--short"], capture_output=True, text=True).stdout
    OUT.mkdir(parents=True, exist_ok=True)
    db = open_db()
    claims = select(db)
    db.close()
    print("claims:", [(c["stratum"], c["id"]) for c in claims], flush=True)

    # Step 1: T1 Sonar
    t = time.time()
    sonar = {}
    for c in claims:
        sonar[c["id"]] = sonar_check(c["claim_text"])
        print(f"sonar {c['id']} {sonar[c['id']]['verdict']} ${sonar[c['id']]['usd']:.5f}", flush=True)
    sonar_wall = time.time() - t
    spent = sum(s["usd"] for s in sonar.values())

    # Step 2: stance (operational count only)
    disagree = {c["id"]: not agrees(c["cvs_tier"], sonar[c["id"]]["verdict"]) for c in claims}

    # Step 3: adjudicate all 20 (smoke-only deviation), 2 batches of 10 with a cap check between them
    items = [dict(key=str(c["id"]), claim_text=c["claim_text"], report_date=c["extracted_at"][:10]) for c in claims]
    adj, skipped = {}, None
    for i, chunk in enumerate((items[:10], items[10:])):
        if i == 1:
            mean = sum(r["usd"] for r in adj.values()) / max(len(adj), 1)
            if spent + 10 * mean * 1.5 > CAP:
                skipped = f"second batch skipped: ${spent:.4f} spent + 10 x ${mean:.4f} x 1.5 > ${CAP:.2f}"
                break
        res = adjudicate_batch(chunk)
        adj.update(res)
        spent += sum(r["usd"] for r in res.values())
        print(f"batch {i + 1}: {len(res)} adjudicated, total spent ${spent:.4f}", flush=True)

    # Step 4: citation checks
    cache = {}
    for rec in adj.values():
        rec["checks"] = []
        for ct in ((rec.get("parsed") or {}).get("citations") or []):
            u = (ct or {}).get("url") or ""
            if u and u not in cache:
                cache[u] = check_url(u)
            rec["checks"].append(dict(url=u, cls=cache.get(u, ("missing", None))[0], stance=(ct or {}).get("stance"),
                                      dated=bool(re.match(r"^\d{4}-\d{2}-\d{2}$", str((ct or {}).get("published_date") or "")))))

    # Step 5: blinded audit sheet for 3 claims (format check)
    rng = random.Random(SEED + 1)
    pick = rng.sample([c for c in claims if str(c["id"]) in adj and adj[str(c["id"])].get("parsed")], 3)
    rows = [dict(audit_id=f"A{n + 1:03d}", claim=c["claim_text"], report_date=c["extracted_at"][:10],
                 label=adj[str(c["id"])]["parsed"].get("label"), explanation=adj[str(c["id"])]["parsed"].get("explanation"),
                 citations=adj[str(c["id"])]["parsed"].get("citations")) for n, c in enumerate(pick)]
    sheet = OUT / "audit_sheet_sample.csv"
    write_sheet(sheet, rows)
    sheet_text = sheet.read_text()
    non_claim = "\n".join(line for line in sheet_text.splitlines())
    for r in rows:
        non_claim = non_claim.replace(r["claim"], "")
    leaks = [w for w in FORBIDDEN_TERMS if re.search(rf"\b{re.escape(w)}\b", non_claim)]

    # Save everything (discarded data)
    with open(OUT / "raw.jsonl", "w") as f:
        for c in claims:
            f.write(json.dumps(dict(claim=c, sonar=sonar[c["id"]], disagree=disagree[c["id"]], adjudication=adj.get(str(c["id"]))),
                               default=str) + "\n")
    status_after = subprocess.run(["git", "-C", str(PRODUCT), "status", "--short"], capture_output=True, text=True).stdout
    report(claims, sonar, sonar_wall, disagree, adj, skipped, spent, rows, leaks, time.time() - t_start, status_before == status_after)
    print(f"DONE spent ${spent:.4f} skipped={skipped} leaks={leaks}", flush=True)


def report(claims, sonar, sonar_wall, disagree, adj, skipped, spent, audit_rows, leaks, wall, unchanged) -> None:
    sv = list(sonar.values())
    av = list(adj.values())
    s_usd = [s["usd"] for s in sv]
    a_usd = [a["usd"] for a in av]
    checks = [ck for a in av for ck in a.get("checks", [])]
    parsed = [a for a in av if a.get("parsed")]
    unresolvable = sum(1 for a in parsed if a["parsed"].get("label") == "UNRESOLVABLE")
    fails = sum(1 for a in av if not a.get("parsed"))
    date_rate = sum(c["dated"] for c in checks) / max(len(checks), 1)
    a_mean = sum(a_usd) / max(len(a_usd), 1)
    s_mean = sum(s_usd) / max(len(s_usd), 1)
    stop_hits = []
    if a_mean > STOP["adj_mean_usd"]:
        stop_hits.append(f"mean adjudication cost ${a_mean:.4f} > ${STOP['adj_mean_usd']}")
    if date_rate < STOP["date_rate"]:
        stop_hits.append(f"citation date rate {date_rate:.0%} < {STOP['date_rate']:.0%}")
    if unresolvable >= STOP["unresolvable"]:
        stop_hits.append(f"UNRESOLVABLE {unresolvable} >= {STOP['unresolvable']}")
    if fails >= STOP["fails"]:
        stop_hits.append(f"parse failures + refusals {fails} >= {STOP['fails']}")
    if skipped:
        stop_hits.append(skipped)
    if leaks:
        stop_hits.append(f"audit sheet leaks: {leaks}")
    turn = sorted({a["batch_id"]: a["batch_turnaround_s"] for a in av}.values())
    n_dis = sum(disagree.values())
    L = ["# Module 2: smoke pilot", "",
         f"*Run {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} by `probe/smoke_pilot.py` per `specs/02-smoke-pilot.md`. "
         f"Wall clock {wall / 60:.1f} min. Product repo unchanged: {'yes' if unchanged else '**NO**'}. "
         "**Operational measurements only. The labels are discarded (`data/smoke_discarded/`) and are not reported here.**", "",
         "## Stop-condition check", "",
         ("**Stop condition hit, so the freeze is not proceeding:** " + "; ".join(stop_hits) + ".") if stop_hits else
         "**No stop condition hit.**", "",
         "| Measure | Value | Threshold |", "|---|---|---|",
         f"| Adjudication cost per claim, mean (max) | ${a_mean:.4f} (${max(a_usd, default=0):.4f}) | at or under ${STOP['adj_mean_usd']} |",
         f"| Citation date rate | {date_rate:.0%} ({sum(c['dated'] for c in checks)} of {len(checks)}) | 75% or more |",
         f"| UNRESOLVABLE | {unresolvable} of {len(parsed)} | under {STOP['unresolvable']} |",
         f"| Parse failures + refusals | {fails} of {len(av)} | under {STOP['fails']} |",
         f"| Audit sheet leak terms (stratum, tier, Sonar, model) | {leaks or 'none'} | none |", "",
         "## Spend", "",
         f"- Module 2 engine spend: **${spent:.4f}** of the $4 cap (Sonar ${sum(s_usd):.4f}, adjudication ${sum(a_usd):.4f}).",
         f"- Piece three total: **${PIECE_SPENT_BEFORE + spent:.4f}** of $50.", "",
         "## Operational detail", "",
         f"- **Sonar:** {len(sv)} calls, ${s_mean:.5f} per claim on average, errors {sum(1 for s in sv if s['verdict'] == 'error')}, "
         f"{sonar_wall:.0f} s total.",
         f"- **Disagreements** (T1 Sonar against the stance implied by the week-one tier): {n_dis} of {len(claims)}. "
         "This is an operational input to the share rule (n = 20), not an estimate.",
         f"- **Adjudication:** {len(av)} claims in {len(turn)} batches, turnaround {', '.join(f'{x / 60:.1f} min' for x in turn)}. "
         f"`pause_turn` continuations: {sum(a.get('continuations', 0) for a in av)}. "
         f"Mean input {sum(a['usage'].get('input_tokens', 0) + a['usage'].get('cache_read_input_tokens', 0) for a in av) / max(len(av), 1):,.0f} tokens, "
         f"mean output {sum(a['usage'].get('output_tokens', 0) for a in av) / max(len(av), 1):,.0f} tokens; "
         f"searches {sum(a['usage'].get('web_search_requests', 0) for a in av)}; fetches {sum(a['usage'].get('web_fetch_requests', 0) for a in av)}.",
         "- **Citation URLs** (ok / blocked / dead / redirect-only / other / error / missing): "
         + " / ".join(str(Counter(c['cls'] for c in checks).get(k, 0)) for k in ('ok', 'blocked', 'dead', 'redirect-only', 'other', 'error', 'missing')) + ".", "",
         "## Projected study cost under the amendment 2 share rule", "",
         f"600 claims. Sonar at the measured ${s_mean:.5f} per claim; adjudication at the measured ${a_mean:.4f} per claim. "
         f"The budget left for the study is $40, the study ceiling. The $50 piece cap has ${50 - PIECE_SPENT_BEFORE - spent:.2f} left after this module. "
         "Disagreement rates are assumptions; the real rate is known only after the T1 Sonar pass.", "",
         "| Disagreement rate | Disagreements | Share chosen | Adjudications | Projected cost |", "|---|---|---|---|---|"]
    for d in (0.15, 0.20, 0.25, 0.30, 0.40):
        n_d = round(600 * d)
        sonar_cost = 600 * s_mean
        chosen = None
        for share in (0.25, 0.20, 0.15, 0.10):
            n_adj = n_d + round(share * (600 - n_d))
            total = sonar_cost + n_adj * a_mean
            if total <= 40:
                chosen = (share, n_adj, total)
                break
        if chosen:
            L.append(f"| {d:.0%} | {n_d} | {chosen[0]:.0%} | {chosen[1]} | ${chosen[2]:.2f} |")
        else:
            n_adj = n_d + round(0.10 * (600 - n_d))
            L.append(f"| {d:.0%} | {n_d} | none fits: merge strata | {n_adj} at 10% | ${sonar_cost + n_adj * a_mean:.2f} |")
    L += ["", "## Audit sheet format check", "",
          f"3 rows in `data/smoke_discarded/audit_sheet_sample.csv`. Columns: `audit_id, claim, report_date, adjudicated_label, explanation, citations, "
          f"auditor_label, auditor_note`. Leak scan outside the claim text: {leaks or 'none found'}.", ""]
    REPORT.write_text("\n".join(L))


if __name__ == "__main__":
    main()
