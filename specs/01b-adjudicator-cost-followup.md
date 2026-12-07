# Module 1b: adjudicator cost follow-up

*Written 2026-10-09 after module 1 stopped (`docs/ADJUDICATOR_PROBE.md`). Approved by Min with a $3 cap. A probe; it sets values the freeze consumes.*

This module runs no test suite, makes no commits to the system-under-study repo (`../verifiednews`), writes no spec-change notes, and modifies no system code. The product DB is not opened; the claims come from module 1's stored results.

## 1. Objective

Measure what Claude Opus adjudication costs per claim through the Message Batches API, at module 1's full settings and at lighter settings, and whether the lighter settings change the labels. The test cases are the 6 disputed claims, where primary figures and repeated reporting differ.

## 2. Inputs

- **Claims.** The 20 claims and their report dates from `data/adjudicator_probe/results.json`, from module 1 (IDs listed in `specs/01-adjudicator-probe.md` and `specs/exclusions.txt`).
- **Prompt.** `PROMPT` in `probe/adjudicator_probe.py`, unchanged.
- **Arm L (lean)**, run on all 20 claims through the Batch API:
  - `claude-opus-5-5`, `output_config.effort` = `medium`;
  - tools: `web_search_20260209` only, with `max_uses` 3, and no `web_fetch`;
  - `max_tokens` 16000.
- **Arm F (full)**, run through the Batch API on the 12 claims module 1 did not reach (including the 6 disputed):
  - module 1's Opus configuration exactly: effort `high`, `web_search_20260209` with `max_uses` 5, `web_fetch_20260209` with `max_uses` 3 and `max_content_tokens` 8000, `max_tokens` 16000.
- **Arm G (Gemini Flash): dropped before running.** The key returned 429 `RESOURCE_EXHAUSTED` for `gemini-3.5-flash` with Google Search grounding, on top of the 0 free quota for 3.1 Pro found in module 1. Gemini needs billing enabled, which is Min's decision.
- **Both arms:**
  - no server-side fallback model;
  - if a batch result ends with `pause_turn`, the turn is continued with synchronous calls (at most 2), costed at standard prices.
- **Prices.**
  - Batch: $2 / $10 per MTok input and output for Opus 5.5. Cache reads at 0.05 times the $4 base and cache writes at 1.25 times the $4 base, halved under batch. Web search at $10 per 1,000, not discounted.
  - Synchronous continuations at module 1's prices.

## 3. Outputs

- `data/adjudicator_followup/raw.jsonl` and `results.json` (gitignored).
- `docs/ADJUDICATOR_FOLLOWUP.md`:
  - per arm: cost per claim (mean, max, and the token and search breakdown), batch turnaround, the label distribution, and the citation metrics from module 1 (URL classes, dates, primary share);
  - arm L against module 1's full run on the 8 overlapping claims, and arm L against arm F on the 12;
  - for the 6 disputed claims, each arm's label, explanation and key citation, shown side by side.

## 4. Done criteria

1. Arm L has a result for all 20 claims, or a recorded error or refusal per claim.
2. Arm F has run or was skipped by the cap rule, with the reason stated.
3. Every cited URL has an HTTP check, with module 1's classes.
4. The report is committed. Total engine spend for the module is at or under $3, stated with the piece-three running total.

## 5. Permitted downstream changes

- Report formatting.
- Diagnostics computed from the stored outputs.

## 6. Forbidden changes

- Changing the claims, the prompt, or either arm's settings after the first batch is created.
- Adding claims or arms.
- Exceeding $3.
- Touching the product repo.

## 7. Stop condition (cap rule)

1. Arm L is submitted first.
2. Arm F is submitted only if (module spend so far) + 12 × (arm L's measured mean cost per claim × 3) is at or under $3. The factor of 3 is a conservative allowance for full against lean.
3. If arm F is skipped, the report says so and gives the measured numbers.
4. Stop after the report. The choice of configuration and design (A or B in the reply of 2026-10-09) is Min's.
