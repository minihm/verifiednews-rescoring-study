# Module 2: smoke pilot

*Run 2026-10-09T05:34:13Z by `probe/smoke_pilot.py` per `specs/02-smoke-pilot.md`. Wall clock 8.5 min. Product repo unchanged: yes. **Operational measurements only. The labels are discarded (`data/smoke_discarded/`) and are not reported here.**

## Stop-condition check

**Stop condition hit, so the freeze is not proceeding:** citation date rate 66% < 75%.

| Measure | Value | Threshold |
|---|---|---|
| Adjudication cost per claim, mean (max) | $0.1041 ($0.1885) | at or under $0.12 |
| Citation date rate | 66% (37 of 56) | 75% or more |
| UNRESOLVABLE | 2 of 20 | under 5 |
| Parse failures + refusals | 0 of 20 | under 3 |
| Audit sheet leak terms (stratum, tier, Sonar, model) | none | none |

## Spend

- Module 2 engine spend: **$2.1639** of the $4 cap (Sonar $0.0817, adjudication $2.0822).
- Piece three total: **$5.8669** of $50.

## Operational detail

- **Sonar:** 20 calls, $0.00408 per claim on average, errors 0, 57 s total.
- **Disagreements** (T1 Sonar against the stance implied by the week-one tier): 3 of 20. This is an operational input to the share rule (n = 20), not an estimate.
- **Adjudication:** 20 claims in 2 batches, turnaround 2.7 min, 3.7 min. `pause_turn` continuations: 0. Mean input 38,205 tokens, mean output 970 tokens; searches 36; fetches 6.
- **Citation URLs** (ok / blocked / dead / redirect-only / other / error / missing): 40 / 11 / 0 / 0 / 3 / 2 / 0.

## Projected study cost under the amendment 2 share rule

600 claims. Sonar at the measured $0.00408 per claim; adjudication at the measured $0.1041 per claim. The budget left for the study is $40, the study ceiling. The $50 piece cap has $44.13 left after this module. Disagreement rates are assumptions; the real rate is known only after the T1 Sonar pass.

| Disagreement rate | Disagreements | Share chosen | Adjudications | Projected cost |
|---|---|---|---|---|
| 15% | 90 | 25% | 218 | $25.15 |
| 20% | 120 | 25% | 240 | $27.44 |
| 25% | 150 | 25% | 262 | $29.73 |
| 30% | 180 | 25% | 285 | $32.12 |
| 40% | 240 | 25% | 330 | $36.81 |

## Audit sheet format check

3 rows in `data/smoke_discarded/audit_sheet_sample.csv`. Columns: `audit_id, claim, report_date, adjudicated_label, explanation, citations, auditor_label, auditor_note`. Leak scan outside the claim text: none found.

## Addendum: diagnosis of the date-rate stop (from stored outputs; no labels used, no further calls)

**Which citations are undated.**
- **By stance:** contradicting 4 of 5 undated, context 6 of 9, supporting 9 of 42. The citations taxonomy b needs, the contradicting ones, are the least dated.
- **By page type:** mostly evergreen or reference pages, such as Wikipedia, Britannica, IMDb, LinkedIn, CDC and energy.gov pages, plus some news and health sites.
- **Fetches:** the adjudicator fetched pages only 6 times across 20 claims.

**Most dates are recoverable without the model.** Anthropic's `web_search_result` blocks carry a `page_age` field ("N days ago"): 222 of 333 search results had one. **17 of the 19 undated citations** have a `page_age` for the same URL in their own search results, and all 4 undated contradicting citations are among them.

**Proposed rule (Min's decision; not applied to the official measurement above).** Where the adjudicator gives no `published_date` for a citation:
- use the `page_age` of the same URL from that adjudication's search results, converted to a date as the batch's submission date minus N days;
- record `date_source` as `model` or `page_age`.

Under this rule the smoke date rate would be **54 of 56 (96%)**, and **5 of 5** contradicting citations would be dated.

**Limit of the rule.** `page_age` is the search index's age for the page, which can be a last-modified date rather than a publication date. For example, a Britannica event page showed "1 days ago". Taxonomy b would then lean toward "superseded". If adopted:
- taxonomy b is reported **twice**, with page_age-only dates and with them treated as undated;
- `date_source` is a recorded field.
