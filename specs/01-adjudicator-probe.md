# Module 1: adjudicator probe

*Written 2026-10-09 under `docs/BRIEF.md` amendment 1. This is a probe; it sets values the freeze consumes.*

This module runs no test suite, makes no commits to the system-under-study repo (`../verifiednews`), writes no spec-change notes, and modifies no system code. The product DB is opened read-only: `mode=ro`, or `mode=ro&immutable=1` when no `-wal` file is present and no pipeline process is running. No `-wal` file means the DB is closed, and a read-only open cannot create the shared-memory file.

## 1. Objective

Choose the T1 adjudicator between Gemini with Google Search grounding and Claude Opus with web search. Each runs on the same 20 out-of-sample claims, and the probe measures:
- cost per claim;
- citation rate;
- how many cited URLs resolve;
- how many citations carry a publication date;
- how often the 2 candidates agree.

## 2. Inputs

- **Product DB (read-only):** `../verifiednews/data/verifiednews.db`.
- **The 20 claims:**
  - 6 claims from the verify pilot whose T0 and T1 Sonar verdicts disagreed and are not fragments: 21857, 22996, 20076, 32395, 27471, 17792 (`docs/VERIFY_PILOT.md`). They are already excluded from the study sample.
  - 14 new claims, 2 from each of the 7 strata in `docs/BRIEF.md` §3, drawn with `random.Random(20261013)` from IDs sorted ascending.
    - The pool is the same as the verify pilot's: main pipeline, has `claim_sources`, extracted at or before 2026-10-06T02:30:38Z, factual or attributional.
    - The 20 verify-pilot claims are excluded, and at most 1 claim is taken per cluster.
    - All 34 probe and pilot claim IDs (the 20 verify-pilot claims plus these 14) are written to `specs/exclusions.txt`. The study sample excludes them.
- **Adjudicator prompt.** Identical text for both candidates. It contains the claim text and the date the claim was reported (`claims.extracted_at`, date only), and nothing about tiers, Sonar, disagreement or source instruments. The text is in `probe/adjudicator_probe.py` (`PROMPT`).
- **Candidate A: Claude Opus.**
  - Model `claude-opus-5-5` via the `anthropic` Python SDK installed in the product venv (0.88.0).
  - Tools: `web_search_20260209` (`max_uses` 5) and `web_fetch_20260209` (`max_uses` 3, `max_content_tokens` 8000).
  - `output_config.effort` = `high`; adaptive thinking (the default on this model); streaming. `pause_turn` is resumed up to 3 times.
  - No server-side fallback model, because a fallback would change the instrument. A refusal is recorded as an outcome.
- **Candidate B: Gemini.**
  - Model `gemini-3.1-pro-preview` (version `3.1-pro-preview-01-2026`) via the REST `generateContent` endpoint.
  - Tool `google_search`; `temperature` 1.0; `thinkingConfig.thinkingLevel` `high`.
  - It is a **preview** model. That is a freeze risk, reported with the result.
- **Prices used for cost:**
  - Opus 5.5: $4 / $20 per MTok, web search $10 per 1,000 searches (platform.claude.com pricing, fetched 2026-10-09).
  - Gemini 3.1 Pro Preview: $2 / $12 per MTok at or under 200k-token prompts, thinking billed as output, grounding $14 per 1,000 search requests (ai.google.dev pricing, fetched 2026-10-09). This is costed at list price, ignoring the 5,000 free requests a month.

## 3. Outputs

- `data/adjudicator_probe/raw.jsonl` (gitignored): every request and response.
- `data/adjudicator_probe/results.json` (gitignored): parsed rows.
- `docs/ADJUDICATOR_PROBE.md`, the report:
  - per candidate: cost per claim (mean and max), wall clock, refusals and parse failures, citation rate, URL resolution counts by class, and date presence;
  - candidate-against-candidate agreement on the 4-way label and on TRUE against not TRUE;
  - for the 6 disputed claims, each candidate's label with its key citation;
  - a per-claim table.
- `specs/exclusions.txt`.

## 4. Done criteria

1. Both candidates have a parsed result (or a recorded refusal or parse failure) for each of the 20 claims.
2. Every cited URL has an HTTP check recorded. The classes are:
   - `ok`: final status 200;
   - `blocked`: 401, 403 or 429;
   - `dead`: 404 or 410;
   - `redirect-only`: the URL stays on a grounding redirect host without resolving;
   - `error`: a timeout or connection failure.
3. The report exists and is committed with `specs/exclusions.txt`.
4. Total engine spend is at or under $8, and is stated in the report.
5. `../verifiednews` `git status --short` is the same before and after the run.

## 5. Permitted downstream changes

- Report formatting.
- Adding diagnostics computed from the stored raw responses.
- Retrying a call that failed for transport reasons (timeout, 5xx, 429), at most 2 retries, recorded.

## 6. Forbidden changes

- Changing the claims, the prompt, the models, the tool configuration or the sampling settings after the first call.
- Showing either candidate any tier, Sonar verdict or the other candidate's output.
- Running on any claim not listed here.
- Exceeding $8.
- Writing to the product repo or DB.

## 7. Stop condition

- Stop **before** any call that would take cumulative spend over $8, and report.
- If either candidate refuses or fails to parse on 5 or more of the 20 claims, stop and report. That candidate is not viable as specified.
- In every case, stop after the report. The choice of adjudicator is made by Min from the report, not by this module.
