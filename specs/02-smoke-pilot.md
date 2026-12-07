# Module 2: smoke pilot of the T1 procedure

*Written 2026-10-09 under `docs/BRIEF.md` amendment 2. This is the pre-freeze smoke pilot required by `docs/PORTFOLIO_DURABLE.md` §5. **It is not the study.** Its outputs are operational measurements only, and its labels are discarded.*

This module runs no test suite, makes no commits to the system-under-study repo (`../verifiednews`), writes no spec-change notes, and modifies no system code. The product DB is opened read-only: `mode=ro`, or `mode=ro&immutable=1` when no `-wal` file is present and no pipeline process is running. No `-wal` file means the DB is closed, and a read-only open cannot create the shared-memory file.

## Context, for a cold session

The study (`docs/BRIEF.md` with amendments 1 and 2) asks how often week-one VerifiedNews CVS verdicts hold up against a later, adjudicated verdict.

**T0** is the stored week-one tier:
- `claims.cvs_tier`;
- `claims.web_verify_result` where a Sonar check ran in week one.

**T1** is built in 2 steps:
1. A **T1 Sonar** re-check, using the product's own Perplexity request.
2. A **blind adjudication** by Claude Opus 5.5 with web search, of every disagreement plus a share of the agreements.

The design has 4 strata (V1, V2 Sonar-checked, V2 mechanical, V4) of 150 claims each. This module runs the whole T1 procedure on 20 claims outside the sample, so the code the real run uses is exercised end to end, and its cost per claim is measured before the freeze.

## 1. Objective

Run the exact T1 code path the study will use on 20 out-of-sample claims. Measure cost per step, the citation date rate, the UNRESOLVABLE rate, `pause_turn` incidence, URL resolution and pipeline errors. Confirm or reject the middle adjudicator settings before the freeze.

## 2. Inputs

- **Product DB (read-only):** `../verifiednews/data/verifiednews.db`.
- **Claims.** 20 new claims, 5 per design-B stratum, drawn with `random.Random(20261014)` from IDs sorted ascending.
  - The population is main-pipeline claims (`pipeline_version IS NULL`) with `claim_sources`, extracted at or before 2026-10-06T02:30:38Z, factual or attributional.
  - Stratum definitions:
    - V1: `cvs_tier = 'V1'`.
    - V2 Sonar-checked: `cvs_tier = 'V2'` and `web_verified_at` not NULL.
    - V2 mechanical: `cvs_tier = 'V2'` and `web_verified_at` NULL.
    - V4: `cvs_tier = 'V4'`.
  - IDs in `specs/exclusions.txt` are excluded, and at most 1 claim is taken per cluster.
  - The 20 IDs are appended to `specs/exclusions.txt`.
- **Study code, written in this module and reused unchanged by the real run.** The freeze references its commit.
  - `t1/sonar.py`: the T1 Sonar request. It is built from `src/verify/web_verify.py` at product commit `563942a`, using `_BASE_URL`, `_MODEL`, `_SYSTEM_PROMPT` and `_TIMEOUT` imported from that module, `max_tokens` 300, `temperature` 0.0, `return_citations` true, and the user message "Verify this claim: {claim_text}". Usage and the raw body are kept. 1 s between calls.
  - `t1/stance.py`: agreement between T0 and T1 Sonar. V1 and V2 imply supported, so T1 `confirmed` agrees. V4 implies contradicted, so T1 `denied` agrees. Every other T1 verdict (`uncertain`, `error`, or the opposite verdict) is a disagreement.
  - `t1/adjudicate.py`: Opus 5.5 through the Message Batches API at the middle settings in `docs/BRIEF.md` amendment 2.
    - Settings: effort `medium`; `web_search_20260209` with `max_uses` 5; `web_fetch_20260209` with `max_uses` 2 and `max_content_tokens` 8000; `max_tokens` 16000; no fallback model; `pause_turn` continued synchronously up to 2 times.
    - Prompt: `PROMPT` from `probe/adjudicator_probe.py`, carrying the claim text and the report date only.
  - `t1/audit_sheet.py`: writes the blinded human-audit sheet, with the claim, report date, adjudicator label, explanation and citations. It carries no stratum, no tier, no Sonar verdict and no model name.
- **Smoke-only deviation.** **All 20 claims are adjudicated**, not just the disagreements plus a share, so that adjudication cost is measured on 20.
- **Prices:**
  - Sonar: the cost reported by the Perplexity API.
  - Opus 5.5 through batch: $2 / $10 per MTok, cache reads $0.10, cache writes $2.50, web search $0.01 per search (not discounted).
  - Synchronous continuations: $4 / $20 per MTok.

## 3. Outputs

- `data/smoke_discarded/`, gitignored: everything the run produces. **These labels are never used in any analysis and never reported as findings.**
- `docs/SMOKE_PILOT.md`, operational measurements only:
  - Sonar cost per claim, plus error and timeout counts;
  - the disagreement count out of 20 (labeled as an operational input to the agreement-share rule, n = 20, not an estimate);
  - adjudication cost per claim (mean and max, with the token and search breakdown);
  - batch turnaround and `pause_turn` count;
  - the UNRESOLVABLE count;
  - citation date rate, URL resolution by class, and parse failures;
  - a sample audit sheet for 3 claims, as a format check;
  - the projected study cost under the amendment 2 share rule, shown as a range over disagreement rates of 15% to 40% with the measured costs.
- `t1/` (committed): the study code.
- `specs/exclusions.txt`, updated.

## 4. Done criteria

1. All 20 claims have a T1 Sonar result and an adjudication result, or a recorded error or refusal.
2. The audit sheet for 3 claims contains none of: stratum, tier, Sonar verdict, model name.
3. `docs/SMOKE_PILOT.md` and `t1/` are committed.
4. Engine spend is at or under **$4** and is stated with the piece-three total.
5. `../verifiednews` `git status --short` is the same before and after the run.

## 5. Permitted downstream changes

- Fixing bugs in `t1/` found by this run. Each fix is listed in the report, and the run is repeated only for the affected step, within the cap.
- Report formatting.

## 6. Forbidden changes

- Changing the adjudicator settings, prompt or model, the Sonar request, or the stance rule.
- Using or reporting any smoke label as a result.
- Exceeding $4.
- Touching the product repo.

## 7. Stop condition

- **Stop and report to Min, and do not freeze,** if any of these holds:
  - mean adjudication cost is over **$0.12** per claim;
  - the citation date rate is under **75%**;
  - UNRESOLVABLE is **5 or more of 20**;
  - parse failures plus refusals are **3 or more of 20**.

  The fallback (lean settings, merging strata, or other changes) is Min's decision.
- Otherwise, stop after the report. The freeze is a separate module and a separate approval.

---

*Note 2026-10-09: the cold dry read required by `docs/PORTFOLIO_DURABLE.md` §6 was **skipped for this module by Min's decision**. The reasons: the module is itself a shakedown run, it has a $4 cap, and its labels are discarded. The freeze module's dry read is not waived by this note.*
