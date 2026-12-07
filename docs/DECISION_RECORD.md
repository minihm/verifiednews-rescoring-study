# Decision record: piece three

*The study was built to inform these 3 VerifiedNews decisions (`docs/BRIEF.md` §1). Evidence is from `docs/RESULTS.md`. The "Decided" and "What happened after" fields are Min's to fill in. Per `docs/PORTFOLIO_DURABLE.md` §2, the piece reports what was actually decided, including where the analysis lost to something else.*

---

## Decision 1: should claims keep getting V2 "Corroborated" from cluster coverage alone, without an individual check?

**Evidence.**
- Mechanical V2 held up 96.4% (95% CI 89.9% to 100%).
- Sonar-checked V2 held up 94.8% (87.2% to 99.4%).
- The difference was inconclusive (−10.4 to +7.2 points). The study detects only differences of about 13 points or more.
- The 2 mechanical-V2 failures were:
  - a court-ruling detail (PARTLY);
  - "Israel strongly supports an agreement for the complete disarmament of Hamas" (FALSE), contradicted within days.

**Study session's recommendation.** Keep the rule for now. The study found no sign of a cost, and a check on every V2 claim would add about $0.004 per claim in Sonar calls without evidence that it helps. Revisit with a larger sample if the product's V2 volume grows.

**Decided (Min, 2026-10-09):** Keep the mechanical V2 rule. The study found no cost, though it can only detect a gap of about 13 points or more.

**What happened after:** _(Min)_

---

## Decision 2: should a single automated Sonar denial set a claim to V4 "Contested"?

**Evidence.**
- Week-one V4 claims held up 23.9% of the time (117 resolved claims; FPC 95% CI 17.3% to 30.5%), so about 3 in 4 were true.
- For 85% to 95% of these failures, the contradicting evidence was published within 7 days of the claim.
- Examples show week-one Sonar explanations that support the claim attached to a "denied" verdict.

**Study session's recommendation.** Stop letting 1 denial set V4. Options, cheapest first:
1. **An explanation-consistency check.** A denial whose own explanation supports the claim does not set V4. This targets the failure seen in the examples, and adds no API calls.
2. Require 2 independent denials. This doubles the cost of every denial and leaves the consistency failure in place.
3. Route denials to a second, different check before V4 is published.

Any of these should be measured before rollout. This study only shows that the current rule is wrong about 3 times in 4 (117 resolved claims; hold-up 17.3% to 30.5%).

**Decided (Min, 2026-10-09):** Add the explanation-consistency check as the first fix: a denial whose own explanation supports the claim does not set V4. Deferred to after portfolio v0 ships: the pipeline runs daily but no decision consumes the tiers yet, so the fix queues behind work with a consumer.

**What happened after:** _(Min)_

---

## Decision 3: should VerifiedNews schedule re-verification at day N?

**Evidence.**
- Supported tiers held up between 92.8% and 98.6% in every age band (0 to 30, 31 to 90, over 90 days; resolved claims per band 29, 59 and 30). V4 stayed between 17.9% and 29.8% in every band.
- Failures were overwhelmingly knowable in week one (wrong-at-T0: 85% to 95%), not superseded later (under 1%).
- The pre-registered routing points to decision 1, the week-one rules, not to re-verification.

**Study session's recommendation.** Do not add scheduled re-verification of supported tiers. The money is better spent fixing the V4 rule at assignment time.

**Decided (Min, 2026-10-09):** No scheduled re-verification. Failures came from week-one rules, not from claims ageing.

**What happened after:** _(Min)_

---

## Also surfaced (not a pre-registered decision)

**Claim extraction quality.** The adjudicator flagged 29 of 275 adjudicated claims as having no checkable content on their own, such as "Putin made this statement on the…". These receive tiers like any other claim. A filter at extraction time is worth considering.
