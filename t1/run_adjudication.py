#!/usr/bin/env python3
"""Module 6: adjudication pass, per specs/06-adjudication.md. Resumable; gated before every batch.

Step 1 (free, no key needed): evaluate the share rule, write results/adjudication_selection.csv, exit 10.
Step 2 (paid, study key required): read the committed selection and adjudicate in gated batches.
Every submitted batch is written to data/study/pending_batches.json before polling, so an
interruption is recovered by collecting that batch rather than paying for it again.
"""

import csv
import json
import math
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from t1 import adjudicate  # noqa: E402
from t1.common import (ADJ_OUT, MODULE2_MEAN_ADJ_USD, SELECTION, SELECTION_SEED, SHARES, SONAR_OUT, STRATA, STUDY,  # noqa: E402
                       STUDY_DATA, append_jsonl, claim_texts, load_sample, read_jsonl)
from t1.spend import ADJ_CHUNK, STUDY_CEILING, WORST_ADJ_USD, Ledger, SpendStop  # noqa: E402

REPORT = STUDY / "docs" / "ADJUDICATION_PASS.md"
PENDING = STUDY_DATA / "pending_batches.json"
FAIL_STOP_SHARE = 0.10


def choose_share(sonar: list[dict], spent: float):
    """Largest share whose projected cost fits. Rounding is Python round(), which rounds halves to even."""
    agree = Counter(x["stratum"] for x in sonar if x["agrees"])
    n_dis = sum(1 for x in sonar if not x["agrees"])
    for share in SHARES:
        n_adj = n_dis + sum(round(share * agree[s]) for s in STRATA)
        if spent + n_adj * MODULE2_MEAN_ADJ_USD <= STUDY_CEILING:
            return share, n_adj
    return None, n_dis + sum(round(SHARES[-1] * agree[s]) for s in STRATA)


def select(sonar: list[dict], share: float) -> list[dict]:
    rng = random.Random(SELECTION_SEED)
    rows = []
    for s in STRATA:
        xs = sorted((x for x in sonar if x["stratum"] == s), key=lambda x: x["claim_id"])
        rows += [dict(claim_id=x["claim_id"], stratum=s, agrees=False, reason="disagreement") for x in xs if not x["agrees"]]
        ag = [x["claim_id"] for x in xs if x["agrees"]]
        rng.shuffle(ag)
        rows += [dict(claim_id=c, stratum=s, agrees=True, reason=f"agreement share {share:.0%}") for c in ag[: round(share * len(ag))]]
    return rows


def selection_committed() -> bool:
    rel = str(SELECTION.relative_to(STUDY))
    tracked = subprocess.run(["git", "-C", str(STUDY), "ls-files", "--error-unmatch", rel], capture_output=True).returncode == 0
    clean = subprocess.run(["git", "-C", str(STUDY), "diff", "--quiet", "HEAD", "--", rel]).returncode == 0
    return tracked and clean


def write_outputs(chunk: list[dict], res: dict, led: Ledger) -> None:
    for r in chunk:
        rec = res[str(r["claim_id"])]
        append_jsonl(ADJ_OUT, dict(claim_id=r["claim_id"], stratum=r["stratum"], **rec))
        led.record(f"claim {r['claim_id']}", rec["usd"])   # after the output, so reconcile can repair a crash


def main() -> int:
    sample = load_sample()
    sonar = read_jsonl(SONAR_OUT)
    if len({x["claim_id"] for x in sonar}) != len(sample):
        print(f"REFUSED: module 5 incomplete ({len(sonar)} of {len(sample)})")
        return 5
    led = Ledger("06-adjudication")
    if not SELECTION.exists():   # step 1: free
        share, n_adj = choose_share(sonar, led.study_total())
        if share is None:
            print(f"STOPPED: no agreement share fits the ${STUDY_CEILING} ceiling ({n_adj} adjudications at 10%). "
                  "Merging strata needs a dated amendment (docs/BRIEF.md amendment 2).")
            return 3
        sel = [dict(r, share=share) for r in select(sonar, share)]
        SELECTION.parent.mkdir(exist_ok=True)
        with open(SELECTION, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["claim_id", "stratum", "agrees", "reason", "share"])
            w.writeheader()
            w.writerows(sel)
        print(f"selection written: share {share}, {len(sel)} claims. Commit {SELECTION.relative_to(STUDY)} before step 2.")
        return 10
    if not selection_committed():
        print("REFUSED: results/adjudication_selection.csv is not committed, or differs from HEAD")
        return 14
    if adjudicate.KEY_SOURCE != "study":
        print("REFUSED: ANTHROPIC_API_KEY not set in the study repo .env (docs/BRIEF.md amendment 4)")
        return 4
    with open(SELECTION) as f:
        sel = [dict(r, claim_id=int(r["claim_id"])) for r in csv.DictReader(f)]
    share = sel[0]["share"] if sel else None
    dates = {r["claim_id"]: r["extracted_at"][:10] for r in sample}
    led.reconcile(read_jsonl(ADJ_OUT))
    pending = json.loads(PENDING.read_text()) if PENDING.exists() else []
    try:
        # Recover batches submitted before an interruption
        for p in list(pending):
            chunk = [r for r in sel if str(r["claim_id"]) in p["keys"]]
            texts = claim_texts([r["claim_id"] for r in chunk])
            items = [dict(key=str(r["claim_id"]), claim_text=texts[r["claim_id"]], report_date=dates[r["claim_id"]]) for r in chunk]
            done = {r["claim_id"] for r in read_jsonl(ADJ_OUT)}
            res = adjudicate.collect_batch(p["batch_id"], p["submitted_at"], items)
            write_outputs([r for r in chunk if r["claim_id"] not in done], res, led)
            pending.remove(p)
            PENDING.write_text(json.dumps(pending))
            print(f"recovered batch {p['batch_id']} ({len(chunk)} claims)", flush=True)
        done = {r["claim_id"] for r in read_jsonl(ADJ_OUT)}
        todo = [r for r in sel if r["claim_id"] not in done]
        texts = claim_texts([r["claim_id"] for r in todo]) if todo else {}
        while todo:
            room = math.floor((STUDY_CEILING - led.study_total()) / WORST_ADJ_USD)
            n = max(1, min(ADJ_CHUNK, room, len(todo)))
            chunk, todo = todo[:n], todo[n:]
            led.gate(n * WORST_ADJ_USD, f"batch of {n}")
            items = [dict(key=str(r["claim_id"]), claim_text=texts[r["claim_id"]], report_date=dates[r["claim_id"]]) for r in chunk]
            sub = adjudicate.submit_batch(items)
            pending.append(sub)
            PENDING.parent.mkdir(parents=True, exist_ok=True)
            PENDING.write_text(json.dumps(pending))           # persisted before polling
            res = adjudicate.collect_batch(sub["batch_id"], sub["submitted_at"], items)
            write_outputs(chunk, res, led)
            pending.remove(sub)
            PENDING.write_text(json.dumps(pending))
            print(f"batch of {n} done; study spend ${led.study_total():.4f}", flush=True)
    except SpendStop as e:
        print("STOPPED:", e)
        return 2
    recs = read_jsonl(ADJ_OUT)
    L = ["# Module 6: adjudication pass", "",
         f"*Agreement share {share}. {len(recs)} of {len(sel)} selected claims adjudicated. Operational summary only; no hold-up rates.*", "",
         "| Stratum | Selected | Adjudicated | Valid label | UNRESOLVABLE | Refusal | Invalid output | Batch errored or expired |",
         "|---|---|---|---|---|---|---|---|"]
    for s in STRATA:
        rs = [x for x in recs if x["stratum"] == s]
        L.append(f"| {s} | {sum(1 for x in sel if x['stratum'] == s)} | {len(rs)} | {sum(1 for x in rs if x.get('parsed'))} | "
                 f"{sum(1 for x in rs if (x.get('parsed') or {}).get('label') == 'UNRESOLVABLE')} | "
                 f"{sum(1 for x in rs if x.get('stop_reason') == 'refusal')} | {sum(1 for x in rs if x.get('invalid_output'))} | "
                 f"{sum(1 for x in rs if x.get('result_type') != 'succeeded')} |")
    fails = sum(1 for x in recs if not x.get("parsed"))
    L += ["", f"Without a valid label: {fails} of {len(recs)}. Study ledger total: ${led.study_total():.4f}; piece total ${led.piece_total():.4f}.", ""]
    REPORT.write_text("\n".join(L))
    if recs and fails / len(recs) > FAIL_STOP_SHARE:
        print(f"STOPPED: {fails} of {len(recs)} without a valid label exceeds 10% (spec 06 stop condition)")
        return 13
    print(f"DONE; study spend ${led.study_total():.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
