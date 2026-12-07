#!/usr/bin/env python3
"""Module 5: T1 Sonar pass over the frozen sample, per specs/05-t1-sonar-pass.md. Resumable."""

import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from t1 import sonar  # noqa: E402
from t1.common import SONAR_OUT, STRATA, STUDY, append_jsonl, claim_texts, load_sample, read_jsonl  # noqa: E402
from t1.spend import WORST_SONAR_USD, Ledger, SpendStop  # noqa: E402
from t1.stance import agrees  # noqa: E402

REPORT = STUDY / "docs" / "T1_SONAR_PASS.md"
ERROR_STOP = 30   # more than 5% of 600


def main() -> int:
    if sonar.KEY_SOURCE != "study":
        print("REFUSED: PERPLEXITY_API_KEY not set in the study repo .env (docs/BRIEF.md amendment 4)")
        return 4
    if not sonar.web_verify_pinned():
        print("REFUSED: ../verifiednews/src/verify/web_verify.py differs from product commit 563942a")
        return 4
    sample = load_sample()
    done = {r["claim_id"] for r in read_jsonl(SONAR_OUT)}
    texts = claim_texts([r["claim_id"] for r in sample])
    led = Ledger("05-t1-sonar")
    led.reconcile(read_jsonl(SONAR_OUT))   # output written but cost not recorded (crash between the 2 writes)
    try:
        for r in sample:
            if r["claim_id"] in done:
                continue
            led.gate(WORST_SONAR_USD, f"Sonar call for claim {r['claim_id']}")
            res = sonar.sonar_check(texts[r["claim_id"]])
            append_jsonl(SONAR_OUT, dict(claim_id=r["claim_id"], stratum=r["stratum"], cvs_tier=r["cvs_tier"],
                                         verdict=res["verdict"], agrees=agrees(r["cvs_tier"], res["verdict"]),
                                         usd=res["usd"], at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                         http_status=res["http_status"], parsed=res["parsed"], citations=res["citations"], body=res["body"]))
            led.record(f"claim {r['claim_id']}", res["usd"])   # after the output, so reconcile can repair a crash
    except SpendStop as e:
        print("STOPPED:", e)
        return 2
    recs = read_jsonl(SONAR_OUT)
    by = {s: [x for x in recs if x["stratum"] == s] for s in STRATA}
    L = ["# Module 5: T1 Sonar pass", "",
         f"*{len(recs)} of {len(sample)} sample claims re-checked. Operational summary only.*", "",
         "| Stratum | Claims | Disagreements | Sonar verdicts | Errors |", "|---|---|---|---|---|"]
    for s in STRATA:
        v = Counter(x["verdict"] for x in by[s])
        L.append(f"| {s} | {len(by[s])} | {sum(not x['agrees'] for x in by[s])} | {dict(v)} | {v.get('error', 0)} |")
    L += ["", f"Sonar spend: ${sum(x['usd'] for x in recs):.4f}. Study ledger total: ${led.study_total():.4f}; piece total ${led.piece_total():.4f}.", ""]
    REPORT.write_text("\n".join(L))
    errors = sum(1 for x in recs if x["verdict"] == "error")
    if errors > ERROR_STOP:
        print(f"STOPPED: {errors} Sonar errors exceed {ERROR_STOP} (spec 05 stop condition); report before module 6")
        return 12
    print(f"DONE {len(recs)} claims; {errors} errors; study spend ${led.study_total():.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
