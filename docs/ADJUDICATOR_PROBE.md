# Module 1: adjudicator probe

*Run 2026-10-09T04:59:34Z by `probe/adjudicator_probe.py` per `specs/01-adjudicator-probe.md`. Wall clock 4.8 min (both candidates in parallel). Product repo unchanged: yes. Stopped early: gemini: 5 or more refusals or parse failures.*

## Spend

Engine spend this module: **$1.8390** (Opus $1.8390, Gemini $0.0000), against the $8 module cap. Computed from returned usage at list prices (spec §2). Gemini grounding is costed at list price; the 5,000 free monthly requests are ignored.

## Candidates side by side

| Measure | Opus 5.5 + web search | Gemini 3.1 Pro Preview + grounding |
|---|---|---|
| Claims returned / parsed | 8 / 8 | 5 / 0 |
| Stop reasons | end_turn 8 | http_429 5 |
| Cost per claim, mean (max) | $0.2299 ($0.3325) | $0.0000 ($0.0000) |
| Wall clock per claim, mean | 21 s | 31 s |
| Labels | TRUE 8 |  |
| Decisive labels with at least 1 citation | 8 of 8 | 0 of 0 |
| Citations returned | 29 | 0 |
| Citation URLs: ok / blocked / dead / redirect-only / other / error / missing | 22 / 3 / 1 / 0 / 0 / 3 / 0 | 0 / 0 / 0 / 0 / 0 / 0 / 0 |
| Citations with a publication date | 25 of 29 | 0 of 0 |
| Citations marked primary | 7 of 29 | 0 of 0 |

**Candidate against candidate** on 0 claims with both labels: same 4-way label 0; same TRUE against not-TRUE 0.

## Per claim

| Claim | Stratum | Week-one tier | Opus label | Gemini label | Claim (truncated) |
|---|---|---|---|---|---|
| 25592 | V1_sonar | V1 | TRUE | none (http_429) | Kay Granger was a Texas Congresswoman |
| 31714 | V1_sonar | V1 | TRUE | none (http_429) | The internet disruption occurred amid renewed fighting between the TPLF and the federal go |
| 24706 | V1_other | V1 | TRUE | none (http_429) | Attorney Ben Crump released information about the autopsy findings. |
| 22737 | V1_other | V1 | TRUE | none (http_429) | The US launched strikes after Iran's declaration |
| 19202 | V2_sonar | V2 | TRUE | none (http_429) | Rumors and disinformation are hindering efforts to contain the Ebola virus in Congo. |
| 18438 | V2_sonar | V2 | TRUE | none (None) | Scott Pelley had a tense clash with a new producer at 60 Minutes |
| 18030 | V2_mechanical | V2 | TRUE | none (None) | The outbreak is driven by the Bundibugyo strain of Ebola |
| 29676 | V2_mechanical | V2 | TRUE | none (None) | Anak Krakatau erupted on Saturday |
| 793 | V3 | V3 | none (None) | none (None) | NASA's Artemis II crew has successfully launched |
| 18152 | V3 | V3 | none (None) | none (None) | Amy Gertner told Genevieve McDonald that she had found sexually explicit texts with severa |
| 25715 | V4 | V4 | none (None) | none (None) | The source of the Ebola outbreak's origin remains unidentified. |
| 21033 | V4 | V4 | none (None) | none (None) | The Finance app development took 20 years |
| 1566 | V5 | V5 | none (None) | none (None) | The average cost of a new car is nearing $50,000. |
| 1679 | V5 | V5 | none (None) | none (None) | The job cuts represent 16% of Snap's workforce |
| 21857 | pilot_disputed | V4 | none (None) | none (None) | Paul Pelosi was involved in a hit-and-run incident on Friday in Napa County, California |
| 22996 | pilot_disputed | V3 | none (None) | none (None) | Waze is receiving four new updates |
| 20076 | pilot_disputed | V5 | none (None) | none (None) | The B-52 plunged to the ground at a rate of nearly a mile a minute |
| 32395 | pilot_disputed | V4 | none (None) | none (None) | The court determined the AI search issue is not an antitrust matter. |
| 27471 | pilot_disputed | V4 | none (None) | none (None) | Wahab won the primary by 26 points |
| 17792 | pilot_disputed | V4 | none (None) | none (None) | Christian Menefee is a 37-year-old lawmaker |

## The 6 disputed claims from the verify pilot

**21857**: Paul Pelosi was involved in a hit-and-run incident on Friday in Napa County, California
- opus: None.  Key citation: none
- gemini: None.  Key citation: none

**22996**: Waze is receiving four new updates
- opus: None.  Key citation: none
- gemini: None.  Key citation: none

**20076**: The B-52 plunged to the ground at a rate of nearly a mile a minute
- opus: None.  Key citation: none
- gemini: None.  Key citation: none

**32395**: The court determined the AI search issue is not an antitrust matter.
- opus: None.  Key citation: none
- gemini: None.  Key citation: none

**27471**: Wahab won the primary by 26 points
- opus: None.  Key citation: none
- gemini: None.  Key citation: none

**17792**: Christian Menefee is a 37-year-old lawmaker
- opus: None.  Key citation: none
- gemini: None.  Key citation: none

Raw requests and responses: `data/adjudicator_probe/raw.jsonl` (gitignored). The choice of adjudicator is Min's, from this report.

## Observations (written after the run, from the stored outputs; no further calls)

**Gemini is not viable as specified.** Every Gemini call returned HTTP 429 `RESOURCE_EXHAUSTED`, and a follow-up request (no cost) showed why:
- the key is on the **free tier**;
- the free-tier quota for `gemini-3.1-pro` is **0** requests and 0 input tokens.

Using Gemini 3.1 Pro needs billing enabled on the Google account; that is Min's decision. The module stopped on its own stop condition (5 failures) after Gemini's 5th claim. Gemini returned no labels, so **candidate-against-candidate agreement was not measured.**

**Opus reached 8 of 20 claims, before the stop.**
- **Coverage gaps.** It reached the V1 Sonar-checked, V1 other, V2 Sonar-checked and V2 mechanical strata only. **None of the V3, V4 or V5 claims and none of the 6 disputed pilot claims were reached.** Whether Opus uses primary figures over repeated reporting (the Wahab and Menefee cases) is therefore untested.
- **Labels.** All 8 labels are TRUE, each with 2 to 4 citations, so these 8 say nothing yet about how well it discriminates.
- **Citations.**
  - URLs: 22 of 29 resolve, 3 blocked, 1 dead, 3 connection errors.
  - Dates: 25 of 29 carry a publication date, which taxonomy b needs.
  - Primary: 7 of 29 are marked primary.
- **Cost.** $0.11 to $0.33 per claim (mean $0.23). The driver is input: 23k to 70k tokens per claim of search results and fetched pages, at $4 per MTok. Each claim made 1 to 4 searches at $0.01, and output was 535 to 1,566 tokens.
- **Speed.** 10 to 28 s per claim.

**Cost against the ceiling: a signal, not a projection.** These 8 claims are the only sample, and they are the easy ones. At about $0.23 per claim, the brief's design (about 450 to 550 adjudications at a 10% to 25% agreement share) would cost about $100 to $125 in adjudication alone, against a $40 ceiling. Levers to consider before the freeze, none applied here:
1. The Batch API, at 50% of token cost, if it supports these server tools. Unverified.
2. Instrument settings: effort, `max_uses`, `max_content_tokens`, and whether `web_fetch` is included. These change the instrument and belong to the freeze.
3. Amendment f: the agreement-audit share at its 10% floor, then merging adjacent tiers.

**Module 1 engine spend: $1.8390. Piece three engine total to date: $1.9197** (verify pilot $0.0807 plus this module), against the $50 cap.
