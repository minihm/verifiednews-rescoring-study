# T1 re-verification pilot

*Plan written and committed 2026-10-09, before any API call. Results are appended below after the run. Approved by Min with a $1 spend cap.*

This is a probe, not the study. It runs no test suite, writes nothing to the product repo or DB (DB opened `mode=ro`), and modifies no product code.

## Question

For claims whose week-one verdict included a Perplexity Sonar check, what does the same check return today, how often does it differ, what does it cost per claim, and how many claims now have a Google fact-check?

## Sample

20 claims from the 4,432 population claims (pin 2026-10-06T02:30:38Z, main pipeline, with `claim_sources`) that carry a T0 Sonar result (`claims.web_verified_at` not NULL). Stratified by T0 `web_verify_result`, drawn with `random.Random(20261012)`:

| T0 Sonar result | Claims drawn |
|---|---|
| confirmed | 10 |
| denied | 5 |
| uncertain | 5 |

`error` and `partially_confirmed` are excluded. Within each stratum the IDs are sorted ascending before drawing.

## T1 calls, product code reused

- **Sonar.** The request is built from `src/verify/web_verify.py` (commit `563942a`, unmodified in the working tree), with `_BASE_URL`, `_MODEL`, `_SYSTEM_PROMPT` and the payload fields imported or copied verbatim: `max_tokens` 300, `temperature` 0.0, `return_citations` true, user message "Verify this claim: {claim_text}". The response is parsed as `verify_claim` parses it. The request is rebuilt rather than calling `verify_claim`, because `verify_claim` discards the `usage` and cost fields the pilot must measure. The raw response is kept.
- **Google Fact Check.** `search_fact_checks` and `find_best_match` from `src/verify/fact_check.py` (commit `563942a`), called unchanged. They are pure HTTP and matching functions.
- **Spacing.** 1 s between Sonar calls (`_RATE_LIMIT_SLEEP`) and 1.2 s between fact-check calls (`_RATE_LIMIT_SECONDS`).

## Measured

For each claim:
- T0 Sonar verdict and T0 CVS tier, against the T1 Sonar verdict;
- T1 independent source count and citations;
- whether a T1 fact-check match exists (none existed at T0 except 12 backfilled claims);
- tokens and cost from the `usage` field;
- wall clock.

Reported: the agreement table, cost per claim (mean and max), and wall clock. No tier is recomputed and nothing is written back.

## Spend cap

A running total of reported cost, or token cost at the docstring prices ($1 per 1M input, $5 per 1M output) when `usage` has no cost field. The run stops before any call that would take the total over $1.00.

---

## Results, run 2026-10-09T03:08:22Z

20 of 20 claims processed. Wall clock 122 s (6.1 s per claim, Sonar plus fact check plus spacing).

### T0 against T1 Sonar verdict

| T0 \ T1 | confirmed | denied | uncertain | error |
|---|---|---|---|---|
| confirmed | 9 | 0 | 1 | 0 |
| denied | 5 | 0 | 0 | 0 |
| uncertain | 2 | 0 | 3 | 0 |

Same verdict at T1: 12 of 20.

### Cost

- Total $0.0807; per claim mean $0.00403, max $0.00426. Basis: {'reported': 20}.
- Tokens per call: input [257, 258, 259, 259, 261, 261, 262, 263, 263, 264, 265, 265, 266, 266, 266, 266, 269, 269, 270, 271], output [48, 49, 50, 52, 68, 72, 73, 75, 78, 78, 78, 80, 84, 86, 89, 90, 93, 94, 97, 105].
- Google Fact Check calls are free (API key quota).

### Fact checks at T1

- Claims with at least 1 fact-check result: 3 of 20. With a match passing `find_best_match`: 1.

### Per claim

| Claim | Type | T0 tier | T0 date | T0 Sonar | T1 Sonar | T1 sources | Fact-check match | Claim (truncated) | T1 explanation |
|---|---|---|---|---|---|---|---|---|---|
| 24878 | factual | V2 | 2026-07-29 | confirmed | confirmed | 5 | none | The earthquake occurred in Kumamoto prefecture on the southern Kyushu island lat | AP and multiple independent outlets report the quake struck Kumamoto, Kyushu, late Tuesday afternoon. |
| 10536 | factual | V1 | 2026-05-10 | confirmed | confirmed | 4 | none | A cruise ship was hit by hantavirus | WHO confirmed an Andes hantavirus outbreak aboard the M/V Hondius cruise ship, including human-to-human transmission. |
| 30601 | factual | V1 | 2026-09-15 | confirmed | confirmed | 4 | none | The order forcing the Michigan coal plant to stay open was issued last year | Michigan's AG confirms the first DOE order was issued May 23, 2025, forcing the plant to remain open. |
| 14986 | factual | V2 | 2026-05-19 | confirmed | confirmed | 4 | none | The two utilities serve 10 million customers in the Southeast. | NextEra and Dominion together serve about 10 million customer accounts across the Southeast. |
| 9322 | factual | V1 | 2026-05-06 | confirmed | confirmed | 2 | Mostly True | Jon Husted is a Republican Senator | Congress.gov identifies Jon Husted as Ohio's Republican U.S. senator, confirmed by his Senate biography. |
| 13923 | attributional | V2 | 2026-05-16 | confirmed | uncertain | 0 | none | A source familiar with the matter confirmed this information to Fox News Digital | The statement is an attribution phrase without a specific underlying claim, so it cannot be independently verified. |
| 27327 | factual | V1 | 2026-08-19 | confirmed | confirmed | 4 | none | The Trump administration is continuing a campaign to dismantle the International | Official statements and Reuters report ongoing sanctions and diplomatic efforts to dismantle or isolate the ICC. |
| 31132 | attributional | V2 | 2026-09-21 | confirmed | confirmed | 2 | none | Yemen's Houthi rebels tried to attack Riyadh with a ballistic missile | Saudi Arabia and AP reported that Houthi rebels launched a ballistic missile toward Riyadh, which was intercepted. |
| 30200 | attributional | V2 | 2026-09-12 | confirmed | confirmed | 3 | none | The Federal Reserve has taken action in response to inflation | The Fed raised rates, tapered purchases, and reduced its balance sheet to address elevated inflation. |
| 26537 | factual | V1 | 2026-08-11 | confirmed | confirmed | 4 | none | OpenAI is rolling out a new cyber-trained AI model | OpenAI says it is rolling out GPT-5.6-Cyber, a model trained for authorized cybersecurity work. |
| 27471 | factual | V4 | 2026-08-21 | denied | confirmed | 6 | none | Wahab won the primary by 26 points | Multiple outlets report Wahab won the June special primary by 26 points. |
| 17792 | factual | V4 | 2026-05-27 | denied | confirmed | 3 | none | Christian Menefee is a 37-year-old lawmaker | Menefee was born April 18, 1988, and serves in Congress; sources identify him as 37 in 2025-26. |
| 32395 | factual | V4 | 2026-10-02 | denied | confirmed | 4 | none | The court determined the AI search issue is not an antitrust matter. | Judge Mehta dismissed the AI-search antitrust suits, finding the alleged conduct was not actionable under antitrust law. |
| 20076 | factual | V5 | 2026-06-17 | denied | confirmed | 3 | none | The B-52 plunged to the ground at a rate of nearly a mile a minute | AP reported tracking data showing a descent rate of 5,056 feet per minute, nearly one mile per minute. |
| 21857 | factual | V4 | 2026-07-05 | denied | confirmed | 5 | none | Paul Pelosi was involved in a hit-and-run incident on Friday in Napa County, Cal | AP, NBC, CNN, ABC News, and the Telegraph report Pelosi hit a parked car and left in Napa County Friday. |
| 11790 | factual | V5 | 2026-05-14 | uncertain | uncertain | 0 | none | The water drainage went unnoticed initially | No specific incident or credible source was provided to verify that the drainage initially went unnoticed. |
| 17549 | attributional | V5 | 2026-05-24 | uncertain | uncertain | 0 | none | The judge identified the prominence of the personalities involved as a complicat | No clear source identifies a specific judge making this statement about a specific case. |
| 18001 | factual | V5 | 2026-05-29 | uncertain | confirmed | 3 | none | Polymarket is a platform where the employee conducted trading activity. | Official records describe Polymarket as an online trading platform, and sources document employees trading there. |
| 22996 | factual | V3 | 2026-07-14 | uncertain | confirmed | 3 | none | Waze is receiving four new updates | Google announced four Waze updates: personalized navigation, less-chatty mode, motorcycle mode, and Gemini features. |
| 30405 | factual | V5 | 2026-09-14 | uncertain | uncertain | 0 | none | The riders were juveniles | The claim lacks context, and search results concern multiple unrelated incidents involving different riders. |

Raw responses: `data/verify_pilot/raw.jsonl` (gitignored by location).

### Observations on the 8 changed verdicts (read from the raw explanations, no further calls)

All 5 T0 denials became T1 confirmations, which does not reconcile with the 10 of 10 T0 confirmations holding. So the changed verdicts were read one by one. Each T0 explanation is compared with the T1 explanation:

| Claim | Change | Reading |
|---|---|---|
| 21857 Pelosi hit-and-run | denied to confirmed | **T0 looks wrong.** The T0 explanation confirms the event and then denies it, and contains garbled text. |
| 22996 Waze 4 updates | uncertain to confirmed | **T0 looks wrong.** T1 names the 4 updates from Google's announcement. |
| 20076 B-52 descent rate | denied to confirmed | **T0 looks wrong.** T1 cites AP tracking data at 5,056 ft per minute. |
| 18001 Polymarket employee | uncertain to confirmed | Unclear. The claim is a fragment. |
| 32395 court and AI search | denied to confirmed | Unclear. The 2 explanations describe different rulings. |
| 27471 Wahab 26 points | denied to confirmed | **T1 may be the wrong one.** T0 cited official results of 38.3% to 17.2% (21 points); T1 cites outlets repeating "26 points". |
| 17792 Menefee age 37 | denied to confirmed | **T1 may be the wrong one.** T0's arithmetic from a 1988-04-18 birth date gives 38 at the claim date; T1 accepts outlets saying 37. |
| 13923 "a source confirmed to Fox" | confirmed to uncertain | The claim is an attribution fragment with no content; T1 says it cannot be verified. |

**Readings, not adjudications:**
- **Sonar moves in both directions over time.** At least 3 changes look like T0 errors corrected, and at least 2 look like T1 accepting widely repeated reporting over primary figures.
- **Sonar re-run at T1 is not a reference that can establish true positives.** Its disagreements with T0 are informative, but their direction needs an adjudicator that checks primary sources.
- **Several T0 denials, which set the claims' tier to V4, are detail disputes** (an age 1 year off, a vote margin), not contradictions of the substance.
- **Google Fact Check adds almost nothing.** 1 of 20 claims has a matching fact-check at T1, so it cannot carry a reference at this scale.
- **Measured cost is $0.0035 to $0.0043 per Sonar call (mean about $0.004)** as reported by the API. That is about 4 times the docstring's $0.001 estimate, which leaves out the per-request fee. These 20 calls are the only sample; this is not a projection.
