# Freeze: piece three, VerifiedNews temporal re-verification

*Frozen 2026-10-09 at git tag `freeze-v1` (the commit that adds this file). This is the pre-registration. Everything below is fixed from this commit on. If any input listed here changes, add a dated amendment note at the end of this file; never edit it silently. Per `docs/PORTFOLIO_DURABLE.md` §5, modules after the freeze may still change how they are built, logged, exported and presented. They may not change what counts as a hit.*

Design sources: `docs/BRIEF.md` with amendments 1 to 4. Probe and pilot evidence:
- `docs/PROBES.md`, `docs/LINKING_PROBE.md`, `docs/VERIFY_PILOT.md`;
- `docs/ADJUDICATOR_PROBE.md`, `docs/ADJUDICATOR_FOLLOWUP.md`;
- `docs/SMOKE_PILOT.md`, `docs/SAMPLE.md`.

## 1. Frozen items

1. **The sample.** `sample/sample.csv`: 600 claims, 150 in each of the strata V1, V2_sonar, V2_mechanical and V4. Drawn by `t1/sample.py` with seed 20261016 under `specs/03-sample-draw.md`, and reproducible byte for byte. `specs/exclusions.txt` lists the 54 pilot and probe claims kept out of it.
2. **The T1 procedure.**
   - **T1 Sonar:** `t1/sonar.py`, the product's `web_verify` request at product commit `563942a`, pinned by a runtime check.
   - **Stance rule:** `t1/stance.py`.
   - **Adjudicator:** `t1/adjudicate.py`, through the Message Batches API.
     - `claude-opus-5-5`, effort `medium`;
     - `web_search_20260209` with `max_uses` 5, and `web_fetch_20260209` with `max_uses` 2 and `max_content_tokens` 8000;
     - `max_tokens` 16000, no fallback model, at most 2 `pause_turn` continuations.
   - **Prompt:** `PROMPT` in `probe/adjudicator_probe.py`, carrying the claim text and report date only.
   - **Valid label:** `t1/adjudicate.py:validate`.
   - **Citation dates:** `t1/dates.py`, using the model's date, else the `page_age` fallback.
3. **Selection.**
   - Every disagreement is adjudicated.
   - The agreement share is the largest of 25%, 20%, 15% and 10% that fits the ceiling at the module 2 measured mean of $0.1041 per adjudication. Python `round()` is used.
   - Agreements are drawn with seed 20261018 (`t1/run_adjudication.py`).
   - The selection file is committed before the first paid call.
4. **Labels and outcomes.** The labels are TRUE, PARTLY, FALSE and UNRESOLVABLE, plus a `malformed` flag. Outcomes are mapped by `t1/analysis.py:outcome`:
   - V1 and V2: TRUE is held; PARTLY and FALSE are not held. The secondary rate counts PARTLY as held.
   - V4: FALSE and PARTLY are held; TRUE is not held.
   - UNRESOLVABLE is unresolved and excluded from rates.
5. **Estimator.** 2-phase inverse-probability weighting within (stratum, agreement) cells, in `t1/analysis.py:weights`.
   - **Change from `docs/BRIEF.md` §4, made at the freeze:** §4 said unadjudicated agreements keep the agreed verdict as their label. The frozen estimator uses the adjudicated agreements' weights instead, which is the standard double-sampling estimator.
   - Claims without a valid label are missing at random within their cell, never imputed, and counted.
6. **Intervals.** Cluster bootstrap within stratum, B = 2000, percentile 95%, seeds from 20261017. V4 also gets a finite-population-corrected normal interval, with N = 241, and its decision rule uses it.
7. **Decision rules.** An interval covering 0 is reported as "inconclusive at this n", never as equality.
   - **H1: V1 minus V2_sonar.** Supported if the 95% interval's lower bound is above 0. Falsified if the upper bound is below 0. Otherwise inconclusive.
     - **Narrowed at the freeze:** amendment 1's wording ("V1 exceeds or equals V2 Sonar-checked", combined with a V2 against V3 test) lost its V3 leg in amendment 2. This strict-difference rule is the one applied.
   - **H2: V2_sonar minus V2_mechanical.** Same rule.
   - **H3: V4 hold-up against 50%.** Uses the FPC interval: supported if its upper bound is under 0.5, falsified if its lower bound is over 0.5.
   - **H4: within V2_mechanical**, the weighted AUC of the composite minus that of coverage volume. Supported if the lower bound is above 0. Reversed if the upper bound is below 0. Otherwise inconclusive. Equivalence is not testable.
   - **Floor:** a stratum with fewer than 20 resolved, adjudicated claims gets its rate shown, and every hypothesis using it is marked "not applied".
8. **Age at T1.** Days from `extracted_at` to the adjudication batch's submission date.
   - **Bands: 0 to 30, 31 to 90, over 90 days**, reported for the 3 supported-stance strata pooled and for V4 separately. Descriptive; feeds decision 3.
   - **Changed at the freeze, before any T1 data existed:** amendment 1 had 4 bands (91 to 150 and over 150 separate). The sample has only about 70 claims from April and May (`docs/SAMPLE.md`), so the over-150 band would be nearly empty.
9. **Failure timing (taxonomy b).** For each not-held claim, find the earliest dated source against the week-one verdict (`contradicts` for V1 and V2, `supports` for V4).
   - **wrong_at_t0:** that date is on or before T0 + 7 days.
   - **superseded:** that date is later.
   - **undated:** no such dated source.

   It is reported with `page_age` dates, and again with `page_age`-only dates treated as undated. Routing goes to decision 1 or decision 3 only when both versions put over 50% of the weighted failures in the same category; otherwise it is unresolved.
10. **Human audit.** n = 30 with a gate of 27, or 50 with a gate of 45 if Min opts in before the draw.
    - The draw uses seed 20261019 over adjudicated claims with a valid label.
    - The sheet shows no stratum, tier, Sonar verdict or model name, with redaction before writing.
    - Agreement is counted on the hold-up outcome.
    - **FAIL stops the study before analysis.**
11. **Stopping rules.** As written in `specs/05` to `specs/08` §7, including:
    - more than 30 Sonar errors;
    - more than 10% of adjudicated claims without a valid label;
    - an audit FAIL;
    - the floor of 20.
12. **Spend.** `t1/spend.py` and `docs/BRIEF.md` amendment 4.
    - Study ceiling $40; piece cap $50, pilots included (spend before the freeze: $5.87); checkpoint $30, needing Min's approval to continue.
    - Adjudication batches of at most 25, gated on a worst case of $0.41 per claim; Sonar gated at $0.01 per call.
    - Kill switch `data/STOP`.
    - Paid modules refuse to run without the study-repo keys.
    - Provider-side limit: a $45 Console workspace limit, set up by Min.

## 2. Frozen files

| File | sha256 (first 16 hex) |
|---|---|
| `sample/sample.csv` | `c911d87bfdba3c9f` |
| `specs/exclusions.txt` | `ed77621f9ada7fb7` |
| `t1/__init__.py` | `e3b0c44298fc1c14` |
| `t1/common.py` | `d9223c978ce560c0` |
| `t1/sonar.py` | `c410f8c10bbc90f3` |
| `t1/stance.py` | `49ee669d3fd1dc5b` |
| `t1/adjudicate.py` | `305c9438b9cc65b4` |
| `t1/dates.py` | `1cf10bc8780040ef` |
| `t1/audit_sheet.py` | `ee17ad0cbf5840c5` |
| `t1/spend.py` | `b6a87a99bdd381e5` |
| `t1/analysis.py` | `2abef85d881bd56f` |
| `t1/sample.py` | `0faf8c87b8220776` |
| `t1/run_sonar_pass.py` | `7b1fff842fc416da` |
| `t1/run_adjudication.py` | `84e46a43df6ac5b2` |
| `t1/run_audit.py` | `f07b49196969867c` |
| `t1/run_analysis.py` | `6057f7aead3e3bec` |
| `probe/adjudicator_probe.py` | `651b240ab55de311` |
| `specs/05-t1-sonar-pass.md` | `48ce81630cec3798` |
| `specs/06-adjudication.md` | `1242ada40484da70` |
| `specs/07-human-audit.md` | `cd948a55ec8dd068` |
| `specs/08-analysis.md` | `705375c2bba953e6` |

`git diff freeze-v1 -- t1/ sample/ specs/` must print nothing for the results to count as pre-registered (`specs/08-analysis.md` §4).

## 3. Pre-freeze checks

- **Smoke pilot** (`docs/SMOKE_PILOT.md`): 20 claims; its labels were discarded. It stopped on the date rate, which passed after amendment 3.
- **Cold dry read** of `specs/05` to `specs/08`, by a fresh subagent with no prior context, 2026-10-09. It found 23 items; 7 were blocking or result-affecting.
  - All were fixed before this commit, except 1 recorded as a known gap: the $0.41 worst case excludes `pause_turn` continuations, which are billed at synchronous prices. None occurred in the 20 smoke claims, and the provider-side limit is the backstop.
  - The fixes: batch crash recovery; label validation; ledger reconciliation; the pin check; a Sonar parse-safety fix; leak redaction; the audit command and interpreter; the selection-commit check; the error-rate stops; the weight rule; column naming; and the freeze tag.
- The `docs/PORTFOLIO_DURABLE.md` §6 dry read was skipped for module 2 by Min's decision, and run for the freeze as required.

---

## Amendment note, 2026-10-09: study keys are copies of the product keys

**Decided by Min after the freeze, before any paid post-freeze module ran.**
- The study `.env`, gitignored by location, holds copies of `ANTHROPIC_API_KEY` and `PERPLEXITY_API_KEY` from `../verifiednews/.env`.
- **No dedicated Console workspace and no dedicated key were created.** So the provider-side $45 workspace limit in item 12 is **not in place** unless Min sets a monthly limit on the workspace the product key belongs to.

Unchanged:
- the code-level safeguards in `t1/spend.py`: the $40 ceiling, the $50 piece cap, batch gates on worst-case cost, the $30 checkpoint and the kill switch;
- the runners' requirement that keys come from the study `.env`.

Consequence:
- **Study spend and product spend now share 1 Anthropic and 1 Perplexity account.** The study's own spend is measured from API usage into `data/spend_ledger.json`, not from account billing.
- The known gap in §3 (`pause_turn` continuations outside the worst case) no longer has a provider-side backstop.

No frozen file in `t1/`, `sample/` or `specs/` changed.

---

## Amendment note, 2026-10-09: the audit (item 10) is done by Claude Fable 5.1, not Min. Decided before the draw.

**Decided by Min** after module 6, before any audit draw.

**Auditor.**
- Claude Fable 5.1 (`claude-fable-5-1`), run as a Claude Code subagent in the study session, not through the API. It runs on Min's subscription, so it adds no API spend.
- **n = 50, gate 45**: the opt-in size from item 10.
- Seed, draw rule, outcome mapping and the stop-on-FAIL rule are unchanged. The frozen sheet `labeling/audit_sheet.csv` is drawn and committed as specified, and Fable's labels are written into its `auditor_label` column.

**Fable's input: stricter than the frozen sheet. Proposed by the study session and recorded here before the draw.**
- **What Fable receives**, in a generated file, `data/labeling/fable_audit_rows.txt` (gitignored):
  - each case's `audit_id`;
  - the claim text and its report date;
  - the adjudicator's cited sources, as URL, publisher and resolved date.
- **What it does not receive:**
  - the adjudicator's label;
  - the adjudicator's explanation;
  - each source's stance (supports, contradicts or context).
- **Reason.** Showing a Claude model another Claude model's verdict would make agreement close to automatic. Fable must reach its own label from the evidence, and it may open those sources and search further.
- **Blinding check.** Fable is told to read only that file. Its tool-call log is checked afterwards for any read of another local file, and **a read of any other local file voids the audit run.**
- Fable echoes the first 6 words of each claim; every echo is checked against the sheet.

**Limit, stated as a limit.**
- The adjudicator and the auditor are both Claude models from 1 vendor, so their errors may be correlated.
- No human or non-Claude check anchors the adjudicator in this study.
- A PASS shows that 2 Claude models agree on the evidence, not that either matches ground truth. The write-up says so in the body.
