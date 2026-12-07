# Module 6: blind adjudication pass

*Post-freeze. Frozen inputs are listed in `docs/FREEZE.md`.*

This module runs no test suite, makes no commits to the system-under-study repo (`../verifiednews`), writes no spec-change notes, and modifies no system code. The product DB is opened read-only.

## Context, for a cold session

Module 5 re-checked the 600 sample claims with Perplexity Sonar and marked each one as agreeing or disagreeing with its week-one tier's stance (`data/study/t1_sonar.jsonl`). This module gets the study's later reference verdict, from Claude Opus 5.5 with web search. It runs on every disagreement, plus a seeded random share of the agreements, which gives a 2-phase design (`docs/BRIEF.md` §4 and amendments 1 to 4).

The adjudicator sees only the claim text and its report date. It returns one of TRUE, PARTLY, FALSE or UNRESOLVABLE, with dated citations.

## 1. Objective

Adjudicate every selected claim once, within the spend safeguards.

## 2. Inputs

- `sample/sample.csv` and `data/study/t1_sonar.jsonl`, which must hold all 600 claims. Otherwise the runner refuses (exit 5).
- **The share rule.** Evaluated once, before any adjudication. The share is the largest of 25%, 20%, 15% and 10% for which:

  > (disagreements + the share of each stratum's agreements, rounded) × $0.1041 (module 2's measured mean) + study spend so far ≤ $40.

  Rounding is Python `round()`, which rounds halves to even (12.5 becomes 12). If none fits, the runner stops (exit 3); merging strata needs a dated brief amendment.
- **Selection.**
  - Every disagreement is selected.
  - One `random.Random(20261018)` instance is used in stratum order V1, V2_sonar, V2_mechanical, V4. For each stratum, the agreement claim IDs are sorted ascending and shuffled, and the first round(share × count) are taken.
  - This is implemented in `t1/run_adjudication.py:select`.
- **Adjudicator.** `t1/adjudicate.py`, through the Message Batches API:
  - model `claude-opus-5-5`, `output_config.effort` medium;
  - `web_search_20260209` with `max_uses` 5, and `web_fetch_20260209` with `max_uses` 2 and `max_content_tokens` 8000;
  - `max_tokens` 16000, no fallback model, and `pause_turn` continued synchronously up to 2 times;
  - prompt `PROMPT` from `probe/adjudicator_probe.py`.
- **Spend.** `t1/spend.py`. Batches hold at most 25 claims. The gate checks the batch's worst case, $0.41 per claim. Near the ceiling the batch size shrinks to fit. **Known gap:** the $0.41 excludes `pause_turn` continuations, billed at synchronous prices; none occurred in 20 smoke claims, and the provider-side $45 workspace limit is the backstop.
- **Valid label.** A result counts only if it parses to a dict whose `label` is TRUE, PARTLY, FALSE or UNRESOLVABLE (`t1/adjudicate.py:validate`). Anything else is recorded with `parsed` null: a refusal (`stop_reason` refusal), invalid output (`invalid_output` true), or a batch result that errored or expired (`result_type` not succeeded).
- **Study `.env`** holding an `ANTHROPIC_API_KEY` from the dedicated Console workspace, which has a $45 monthly limit. Step 1 needs no key. Step 2 refuses without it (exit 4).
- **Command:** `../verifiednews/.venv/bin/python t1/run_adjudication.py`, with `PYTHONDONTWRITEBYTECODE=1`.

## 3. Outputs

- `results/adjudication_selection.csv` (committed): the selected claims, with `claim_id, stratum, agrees, reason, share`.
- `data/study/adjudications.jsonl` (gitignored): 1 record per adjudicated claim, as returned by `t1/adjudicate.adjudicate_batch` plus `claim_id` and `stratum`.
- `docs/ADJUDICATION_PASS.md`: per-stratum counts of selected, adjudicated, parsed, UNRESOLVABLE and refusals or errors, plus the spend. **No hold-up rates.**

## 4. Steps

1. Run the command once. It evaluates the share rule, writes `results/adjudication_selection.csv`, and exits with code 10 **before any paid call**. No API key is needed for this step.
2. **Commit `results/adjudication_selection.csv`.** The selection is fixed from that commit on.
3. Run the command again. It refuses (exit 14) unless the selection file is tracked by git and identical to HEAD. It never redraws the selection. It adjudicates in gated batches, and writes each batch's ID to `data/study/pending_batches.json` before polling. After an interruption, re-run it: it first collects any pending batch from the API (never resubmitting it), then continues.
4. Commit `docs/ADJUDICATION_PASS.md`.

## 5. Done criteria

1. Every claim in `results/adjudication_selection.csv` has exactly 1 record in `data/study/adjudications.jsonl`.
2. The selection was committed before the first record's `submitted_at`.
3. The ledger's study total is at or under $40.
4. `../verifiednews` is unchanged.

## 6. Permitted downstream changes

- Resuming after an interruption.
- Report formatting.

## 7. Forbidden changes

- Changing the selection, the share, the adjudicator settings, the prompt or the model.
- Re-adjudicating a claim that already has a record. Refusals and parse failures stay as recorded; module 8 treats them as missing.
- Showing the adjudicator any tier, Sonar verdict, or the fact that a claim was selected as a disagreement.

## 8. Stop condition

- **Any spend gate (exit 2):** report to Min.
  - At the $30 checkpoint, report the spend, the batches done and the projected remainder. Only Min creates `data/CHECKPOINT_APPROVED_30`.
  - At the ceiling, report. Continuing needs a dated amendment.
- **Claims without a valid label over 10% of adjudicated claims:** the runner exits 13 after writing the report. Report to Min before module 7.
- Otherwise, stop after the report. Module 7 needs Min.
