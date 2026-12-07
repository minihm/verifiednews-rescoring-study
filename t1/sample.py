#!/usr/bin/env python3
"""Module 3: seeded stratified sample draw, per specs/03-sample-draw.md. No API calls."""

import csv
import random
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

STUDY = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(STUDY / "probe"))
from adjudicator_probe import open_db  # noqa: E402

PRODUCT = STUDY.parent / "verifiednews"
OUT = STUDY / "sample" / "sample.csv"
REPORT = STUDY / "docs" / "SAMPLE.md"
EXCL = STUDY / "specs" / "exclusions.txt"
POP_CUTOFF = "2026-10-06T02:30:38Z"
SEED = 20261016
PER_STRATUM = 150
CLUSTER_CAP = 3
STRATA = [
    ("V1", "AND c.cvs_tier='V1'"),
    ("V2_sonar", "AND c.cvs_tier='V2' AND c.web_verified_at IS NOT NULL"),
    ("V2_mechanical", "AND c.cvs_tier='V2' AND c.web_verified_at IS NULL"),
    ("V4", "AND c.cvs_tier='V4'"),
]
COLS = ["claim_id", "stratum", "cluster_id", "cvs_tier", "web_verify_result", "claim_type", "extracted_at"]
BASE = """FROM claims c WHERE c.pipeline_version IS NULL AND c.extracted_at <= ?
          AND c.claim_type IN ('factual','attributional')
          AND EXISTS (SELECT 1 FROM claim_sources s WHERE s.claim_id = c.id)"""


def draw(db) -> tuple[list[dict], dict]:
    excl = {int(x) for x in EXCL.read_text().split() if x.isdigit()}
    rng = random.Random(SEED)
    rows, meta = [], {}
    for name, cond in STRATA:
        pop = [dict(r) for r in db.execute(
            f"SELECT c.id AS claim_id, c.cluster_id, c.cvs_tier, c.web_verify_result, c.claim_type, c.extracted_at {BASE} {cond} ORDER BY c.id",
            (POP_CUTOFF,))]
        elig = [r for r in pop if r["claim_id"] not in excl]
        rng.shuffle(elig)
        per_cluster, picked = Counter(), []
        for r in elig:
            if per_cluster[r["cluster_id"]] >= CLUSTER_CAP:
                continue
            per_cluster[r["cluster_id"]] += 1
            picked.append(dict(r, stratum=name))
            if len(picked) == PER_STRATUM:
                break
        meta[name] = dict(pop=len(pop), elig=len(elig), picked=picked)
        rows += picked
    return rows, meta


def write_csv(rows, path) -> None:
    path.parent.mkdir(exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    status_before = subprocess.run(["git", "-C", str(PRODUCT), "status", "--short"], capture_output=True, text=True).stdout
    db = open_db()
    rows, meta = draw(db)
    write_csv(rows, OUT)
    rows2, _ = draw(db)                       # reproducibility check: a second, independent draw
    tmp = OUT.with_suffix(".check.csv")
    write_csv(rows2, tmp)
    identical = tmp.read_bytes() == OUT.read_bytes()
    tmp.unlink()
    db.close()
    status_after = subprocess.run(["git", "-C", str(PRODUCT), "status", "--short"], capture_output=True, text=True).stdout

    excl = {int(x) for x in EXCL.read_text().split() if x.isdigit()}
    ids = [r["claim_id"] for r in rows]
    checks = dict(n=len(rows), dup=len(ids) - len(set(ids)), in_excl=sum(i in excl for i in ids),
                  cap_ok=all(v <= CLUSTER_CAP for v in Counter((r["stratum"], r["cluster_id"]) for r in rows).values()),
                  identical=identical, product_unchanged=status_before == status_after)
    L = ["# Study sample", "",
         f"*Drawn {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} by `t1/sample.py` per `specs/03-sample-draw.md`. "
         f"Seed {SEED}. No API calls. Binding from the freeze (module 4).*", "",
         "## Checks", "",
         f"- Rows: {checks['n']} (target 600). Duplicates: {checks['dup']}. IDs from `specs/exclusions.txt`: {checks['in_excl']}. "
         f"At most {CLUSTER_CAP} claims per cluster per stratum: {'yes' if checks['cap_ok'] else '**NO**'}.",
         f"- A second draw is byte-identical: {'yes' if identical else '**NO**'}. Product repo unchanged: {'yes' if checks['product_unchanged'] else '**NO**'}.", "",
         "## Per stratum", "",
         "| Stratum | Population | After exclusions | Drawn | Share of population | Distinct clusters | Clusters with 1 / 2 / 3 claims | factual / attributional |",
         "|---|---|---|---|---|---|---|---|"]
    for name, _ in STRATA:
        m = meta[name]
        p = m["picked"]
        cc = Counter(r["cluster_id"] for r in p)
        sizes = Counter(cc.values())
        types = Counter(r["claim_type"] for r in p)
        L.append(f"| {name} | {m['pop']:,} | {m['elig']:,} | {len(p)} | {100 * len(p) / max(m['pop'], 1):.1f}% | {len(cc)} | "
                 f"{sizes.get(1, 0)} / {sizes.get(2, 0)} / {sizes.get(3, 0)} | {types.get('factual', 0)} / {types.get('attributional', 0)} |")
    short = [n for n, _ in STRATA if len(meta[n]["picked"]) < PER_STRATUM]
    L += ["", f"Shortfall: {', '.join(short) if short else 'none'}.", "",
          "## Extraction month by stratum", "", "The age at T1 is measured from these dates.", "",
          "| Month | " + " | ".join(n for n, _ in STRATA) + " |", "|---|" + "---|" * len(STRATA)]
    months = sorted({r["extracted_at"][:7] for r in rows})
    by = defaultdict(Counter)
    for r in rows:
        by[r["stratum"]][r["extracted_at"][:7]] += 1
    for mth in months:
        L.append(f"| {mth} | " + " | ".join(str(by[n][mth]) for n, _ in STRATA) + " |")
    L += ["", "V4 note: every V4 claim was set by a week-one Sonar denial. "
          f"Week-one Sonar results in the V2_sonar draw: {dict(Counter(r['web_verify_result'] for r in meta['V2_sonar']['picked']))}.", ""]
    REPORT.write_text("\n".join(L))
    print(checks, "shortfall:", short)


if __name__ == "__main__":
    main()
