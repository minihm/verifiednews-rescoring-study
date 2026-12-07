# Module 5: T1 Sonar pass

*Post-freeze. Frozen inputs are listed in `docs/FREEZE.md`; run at the freeze commit or later, with no change to frozen files.*

This module runs no test suite, makes no commits to the system-under-study repo (`../verifiednews`), writes no spec-change notes, and modifies no system code. The product DB is opened read-only, through `open_db` in `probe/adjudicator_probe.py`.

## Context, for a cold session

The study (`docs/BRIEF.md`, amendments 1 to 4) asks how often week-one VerifiedNews verification tiers hold up against a later, cited verdict. The sample is 600 claims in 4 strata of 150 (`sample/sample.csv`, `docs/SAMPLE.md`):

| Stratum | Week-one tier | Week-one Sonar check |
|---|---|---|
| V1 | `cvs_tier` V1 | any |
| V2_sonar | `cvs_tier` V2 | yes |
| V2_mechanical | `cvs_tier` V2 | no |
| V4 | `cvs_tier` V4 | yes (set by a Sonar denial) |

This module re-checks every sample claim with the product's own Perplexity Sonar request. Its only purpose is to mark each claim as agreeing or disagreeing with the stance its week-one tier implies, which decides which claims module 6 adjudicates.

## 1. Objective

Record one T1 Sonar verdict for each of the 600 sample claims, plus whether it agrees with the week-one stance.

## 2. Inputs

- `sample/sample.csv`.
- The claim text, read from the product DB by `t1/common.py:claim_texts`.
- `t1/sonar.py`: the product's `web_verify` request at product commit `563942a`, with `max_tokens` 300, `temperature` 0.0, and the claim text only.
- `t1/stance.py`: the stance rule.
  - V1 and V2 imply supported, so a T1 verdict of `confirmed` agrees.
  - V4 implies contradicted, so a T1 verdict of `denied` agrees.
  - Every other T1 verdict disagrees.
- `t1/spend.py`: the ledger and the gate. The worst case is $0.01 per call. The study ceiling is $40, the piece cap $50, and the checkpoint $30.
- **Study `.env`** at the study repo root, holding a `PERPLEXITY_API_KEY`. The runner refuses to start without it (exit 4).
- **Pin check.** The runner refuses (exit 4) unless `../verifiednews/src/verify/web_verify.py` is identical to product commit `563942a` (`t1/sonar.py:web_verify_pinned`).
- **Command:** `../verifiednews/.venv/bin/python t1/run_sonar_pass.py` from the study repo root, with `PYTHONDONTWRITEBYTECODE=1`.

## 3. Outputs

- `data/study/t1_sonar.jsonl` (gitignored): 1 record per claim, with fields `claim_id, stratum, cvs_tier, verdict, agrees, usd, at, http_status, parsed, citations, body`.
- `data/spend_ledger.json` (gitignored): 1 entry per call.
- `docs/T1_SONAR_PASS.md`: per-stratum claim counts, disagreements, verdict counts, errors, and the spend.

## 4. Done criteria

1. `data/study/t1_sonar.jsonl` holds exactly 600 distinct `claim_id`s, the same set as `sample/sample.csv`. Each output record is written before its ledger entry; on every start the runner adds ledger entries for any record missing one (`Ledger.reconcile`).
2. `docs/T1_SONAR_PASS.md` exists and is committed.
3. The ledger's study total equals the sum of `usd` in the output, to within $0.001.
4. `../verifiednews` `git status --short` is the same before and after.

## 5. Permitted downstream changes

- Re-running the command after an interruption. It resumes, skipping claims already recorded.
- Report formatting.

## 6. Forbidden changes

- Any change to `t1/sonar.py`, `t1/stance.py`, `t1/spend.py` or `sample/sample.csv`.
- Re-checking a claim that already has a record, for example to change an error.

  A Sonar `error` verdict is a disagreement, by the stance rule. `error` covers transport failures, non-200 responses, and 200 responses whose body is not the expected JSON (`t1/sonar.py` returns `error` for all of these without raising).
- Calling any other API.

## 7. Stop condition

- The runner stops on its own at any spend gate (exit 2): the ceiling, the piece cap, the $30 checkpoint, or `data/STOP`. Report to Min; continuing past the checkpoint needs `data/CHECKPOINT_APPROVED_30`, which only Min creates.
- If more than 30 of the 600 calls (5%) return `error`, the runner exits 12 after writing the report. Report to Min before module 6, because a transport problem would inflate the disagreements.
- Otherwise, stop after the report. Module 6 needs Min's go-ahead.
