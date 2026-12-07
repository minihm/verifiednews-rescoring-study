# What a week-one verification verdict is worth

*Draft for review, 2026-10-09. Portfolio piece three, VerifiedNews. Every number comes from committed artifacts in this repo. Pre-registered results are in `docs/RESULTS.md`; the pre-registration is `docs/FREEZE.md` (tag `freeze-v1`).*

## The question

VerifiedNews assigns every extracted news claim a verification tier within its first week:
- **V1** Verified;
- **V2** Corroborated;
- **V3** Reported;
- **V4** Contested;
- **V5** Unverified.

A tier is assigned from the evidence available then and is not revisited, even though much more is known months later. The study asks how often those week-one verdicts hold up against a later verdict built from cited evidence, and whether the route by which a claim reached its tier matters.

It was built to inform 3 product decisions:
1. Whether to keep giving V2 "Corroborated" to claims that were never checked individually.
2. Whether a single automated denial should mark a claim V4 "Contested".
3. Whether to add scheduled re-verification, and after how many days.

## How week-one verdicts are made

Tiers come from 2 routes.

- **The mechanical rule.** A claim reaches V2 when its story cluster has 3 or more outlets across 2 or more bias categories with mean factuality at least 0.6. The pipeline links every article in a cluster to every claim in it, so the rule measures how widely the story was covered and does not check whether those outlets stated that particular claim. **11,246 of the 13,347 V2 claims in the study population got V2 this way.**
- **A Perplexity Sonar web check, usually within a day.** It runs on V3 and V5 claims and moves them:
  - a confirmation with an official source moves the claim to V1;
  - a confirmation with 2 or more sources moves it to V2;
  - a denial moves it to V4.

  **Every V4 claim in the population was set by a single Sonar denial.**

The scoring and tier code has been static since May 2026, while ingest has run daily throughout.

## Design

- **Population.** 16,181 factual and attributional claims from the main pipeline, extracted on or before 2026-10-06.
- **Sample.** 600 claims, seeded and stratified: 150 each from V1, V2 Sonar-checked, V2 mechanical and V4. At most 3 claims per story cluster. V3 and V5 were dropped to fit the budget.
- **T1, the later verdict.** Built in 2 phases:
  1. Every sample claim was re-checked with the product's own Sonar request.
  2. Claude Opus 5.5 with web search adjudicated:
     - every claim where Sonar now disagreed with the week-one tier's stance (167);
     - a seeded 25% of the agreements (108).

     That makes 275 adjudications in total.
- **Blinding.** The adjudicator saw only the claim text and its report date, and returned TRUE, PARTLY, FALSE or UNRESOLVABLE with dated citations.
- **Estimate.** Hold-up rates are 2-phase inverse-probability-weighted estimates with cluster-bootstrap 95% intervals. V4 also gets a finite-population correction, because the sample covers 62% of that stratum.
- **Pre-registration.** Everything was committed and tagged before the first post-freeze paid call:
  - the sample, the procedure, the estimator and the decision rules;
  - the audit gate;
  - a $40 spend ceiling.
- **The audit gate.** A second model, Claude Fable 5.1, re-judged 50 randomly drawn adjudicated claims. It saw the same cited sources but not the adjudicator's label or reasoning. The gate required 45 of 50 outcomes to agree, and **47 agreed.**

## Results

| Week-one tier | Held up at T1 | 95% interval | Resolved claims |
|---|---|---|---|
| V1 Verified | 98.6% | 96.3% to 100% | 40 |
| V2 Corroborated, Sonar-checked | 94.8% | 87.2% to 99.4% | 37 |
| V2 Corroborated, mechanical rule only | 96.4% | 89.9% to 100% | 41 |
| V4 Contested | **23.9%** | **17.3% to 30.5%** (FPC) | 117 |

For V1 and V2, "held up" means the later verdict was TRUE. For V4, it means the claim was in fact FALSE or PARTLY, so the denial had substance. UNRESOLVABLE claims are excluded from the rates: between 11% and 21% of adjudicated claims per stratum.

**About 3 in 4 claims marked Contested in week one were true** (117 resolved claims; hold-up 23.9%, 95% interval 17.3% to 30.5%, so between 69.5% and 82.7% were true). H3 is supported, because the interval lies entirely below 50%. Supported tiers held up between 94.8% and 98.6% of the time.

**The mechanical V2 rule shows no sign of being worse than an individual check:** 96.4% against 94.8%. But the interval on the difference runs from 10 points against to 7 points for, so the study cannot claim the 2 are equal (H2 inconclusive at this n). V1 against V2 Sonar-checked is likewise inconclusive (H1).

**The failures were knowable in week one.** For each verdict that did not hold up, the study took the earliest dated source against it. Between **85% and 95%** of those sources were published within 7 days of the claim; the range depends on whether search-index page ages are accepted as dates, and under 1% were superseded by later events. The pre-registered routing therefore points to the week-one tier rules (decision 1).

**Age did not change the picture.** Supported tiers held between 92.8% and 98.6% at 0 to 30, 31 to 90 and over 90 days (resolved claims per band: 29, 59 and 30). V4 stayed between 17.9% and 29.8% in every band (17, 42 and 58). These rates are computed on resolved claims and exclude UNRESOLVABLE ones.

**SRQ as a predictor (H4) could not be tested in practice.** The mechanical-V2 stratum had only 2 claims that failed to hold up, so the AUC comparison rests on 2 cases. The pre-registered floor applies to resolved claims (41) and has no rule for the number of failures, so it did not catch this.

## Examples (illustrative; outside the pre-registration)

Week-one V4 claims the adjudicator found TRUE, with the week-one Sonar explanation:

- *"The New Hampshire Senate election is to replace Jeanne Shaheen."* Week one: "Shaheen is the incumbent and is not seeking reelection, so the 2026 NH Senate race is to replace her, not reelect her." The explanation supports the claim, yet the verdict was a denial.
- *"An August CPI report was released in 2026."* Week one: "BLS shows July 2026 CPI was released Aug. 12." That too is consistent with the claim.

In both, the week-one Sonar verdict contradicts its own explanation. This pattern was observed in examples; its rate was not measured.

The supported-tier failures were few (8 of 118 resolved claims) and mostly wrong details:
- an interview length (45 minutes against "hour-long");
- a date ("today" for a policy published the day before);
- a claim that Saudi Arabia is the top oil producer, against EIA data showing the United States.

## What the result means for the decisions

The decision record, with what was decided, is in `docs/DECISION_RECORD.md`.

1. **The week-one tiers fail at the V4 rule.** A single automated denial marked mostly true claims as contested: about 3 in 4 (117 resolved claims; hold-up 17.3% to 30.5%), even though the contradicting evidence was already published at the time.
2. **The cluster-level V2 rule showed no cost here.** That is weak evidence, because the study can only detect differences of about 13 points or more.
3. **Re-verifying supported tiers months later would change little,** given that they held at 92.8% to 98.6% with no decay by age.

## Limits

- **T1 is a model's verdict, and no human ground truth anchors it.** The adjudicator (Claude Opus 5.5) and the auditor (Claude Fable 5.1) are both Claude models, so their errors may be correlated. A human audit was planned and replaced by the model audit at Min's decision, to save time. A Gemini check was planned and could not run, because the key had no quota.
- **Unresolved claims are excluded.** 40 of 275 adjudicated claims were UNRESOLVABLE. If those differ systematically from the resolved ones, the rates move.
- **Many claims lacked checkable content.** The adjudicator flagged 29 of 275 as malformed, for example "Putin made this statement on the…" with no referent. That is a claim-extraction problem in the product, separate from verification.
- **The sample covers 4 tiers.** V3 and V5 were dropped for cost; their behavior is unmeasured.
- **Dates partly come from a search index.** Up to 15% of failures are dated only by a search index's page age, which can be a last-modified date, so the routing was checked under both dating rules and holds under each.
- **The instrument changed between T0 and T1 for some claims.** Week-one Sonar and T1 Sonar are the same request a few months apart, whereas the adjudicator is a different system.

## How the study got here

The design was changed 3 times by probes, before any result existed:

1. **GDELT was abandoned.** A capture of later coverage through GDELT was abandoned when it turned out GDELT had been removed from the product pipeline and was never the instrument for 95% of clusters.
2. **In-corpus linking was retired.** Linking later articles to each claim's story with the product's own clustering rule reached only 14 of 50 same-event links (28%) against a 90% bar. After a month, linked coverage was nearly always a different event in the same storyline.
3. **Adjudicated re-verification replaced both.** A 20-claim pilot showed that re-running Sonar alone could not serve as a reference: it reversed itself in both directions, sometimes adopting widely repeated figures over primary ones. That is why T1 uses an independent adjudicator that must cite sources.

Those findings are recorded in `docs/PROBES.md`, `docs/LINKING_PROBE.md`, `docs/VERIFY_PILOT.md`, `docs/ADJUDICATOR_PROBE.md`, `docs/ADJUDICATOR_FOLLOWUP.md` and `docs/SMOKE_PILOT.md`.

## Cost

**Engine spend (API, as measured from returned usage): $36.83 in total**, against a $50 cap.

| Item | Claude API | Perplexity |
|---|---|---|
| Pilots and probes before the freeze | $5.70 | $0.16 |
| Study run (Sonar pass and adjudication) | $28.51 | $2.46 |

The study run came to $30.96, against a $40 ceiling.

**Inference spend for the study sessions** is not included and was not measured. That covers the Claude Code session, and the Fable subagents for linking labels, the dry read and the audit, which ran on a subscription.

## Reproducing it

`sample/sample.csv` and the `t1/` code at tag `freeze-v1`, with the module specs `specs/05` to `specs/08`. Raw API responses are kept locally under `data/` and are not published.
