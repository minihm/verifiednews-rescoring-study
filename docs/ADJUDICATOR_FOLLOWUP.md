# Module 1b: adjudicator cost follow-up

*Run 2026-10-09T05:17:14Z by `probe/adjudicator_followup.py` per `specs/01b-adjudicator-cost-followup.md`. Arm G (Gemini Flash) was dropped before running: the key returned 429 for Gemini with grounding (see spec §2).*

**Engine spend this module: $1.7833** of the $3 cap. Piece three total: $3.7030 of $50 (verify pilot $0.0807, module 1 $1.8390).

**Arm F skipped:** cap rule: $1.7833 + $3.2099 > $3.00.

| Measure | Arm L |
|---|---|
| Settings | effort medium, search 3, no fetch |
| Claims / parsed | 20 / 20 |
| Stop reasons | end_turn 20 |
| Cost per claim, mean (max) | $0.0892 ($0.1256) |
| Input tokens per claim, mean (incl. cache reads) | 31,253 |
| Output tokens per claim, mean | 816 |
| Searches, total | 37 |
| Batch turnaround | 2.7 min |
| Labels | PARTLY 2, TRUE 14, UNRESOLVABLE 4 |
| Citation URLs ok / blocked / dead / redirect / other / error / missing | 36 / 5 / 1 / 0 / 0 / 2 / 0 |
| Citations dated | 26 of 44 |
| Citations marked primary | 10 of 44 |

## Agreement

- Arm L against module 1's full synchronous run, 8 overlapping claims: same label on 6.

## Per claim

| Claim | Stratum | Week-one tier | Module 1 full | Arm L | Arm F | Claim (truncated) |
|---|---|---|---|---|---|---|
| 25592 | V1_sonar | V1 | TRUE | TRUE | - | Kay Granger was a Texas Congresswoman |
| 31714 | V1_sonar | V1 | TRUE | TRUE | - | The internet disruption occurred amid renewed fighting between the TPLF and the  |
| 24706 | V1_other | V1 | TRUE | TRUE | - | Attorney Ben Crump released information about the autopsy findings. |
| 22737 | V1_other | V1 | TRUE | UNRESOLVABLE | - | The US launched strikes after Iran's declaration |
| 19202 | V2_sonar | V2 | TRUE | TRUE | - | Rumors and disinformation are hindering efforts to contain the Ebola virus in Co |
| 18438 | V2_sonar | V2 | TRUE | TRUE | - | Scott Pelley had a tense clash with a new producer at 60 Minutes |
| 18030 | V2_mechanical | V2 | TRUE | TRUE | - | The outbreak is driven by the Bundibugyo strain of Ebola |
| 29676 | V2_mechanical | V2 | TRUE | UNRESOLVABLE | - | Anak Krakatau erupted on Saturday |
| 793 | V3 | V3 | - | TRUE | - | NASA's Artemis II crew has successfully launched |
| 18152 | V3 | V3 | - | TRUE | - | Amy Gertner told Genevieve McDonald that she had found sexually explicit texts w |
| 25715 | V4 | V4 | - | TRUE | - | The source of the Ebola outbreak's origin remains unidentified. |
| 21033 | V4 | V4 | - | UNRESOLVABLE | - | The Finance app development took 20 years |
| 1566 | V5 | V5 | - | TRUE | - | The average cost of a new car is nearing $50,000. |
| 1679 | V5 | V5 | - | TRUE | - | The job cuts represent 16% of Snap's workforce |
| 21857 | pilot_disputed | V4 | - | TRUE | - | Paul Pelosi was involved in a hit-and-run incident on Friday in Napa County, Cal |
| 22996 | pilot_disputed | V3 | - | PARTLY | - | Waze is receiving four new updates |
| 20076 | pilot_disputed | V5 | - | TRUE | - | The B-52 plunged to the ground at a rate of nearly a mile a minute |
| 32395 | pilot_disputed | V4 | - | UNRESOLVABLE | - | The court determined the AI search issue is not an antitrust matter. |
| 27471 | pilot_disputed | V4 | - | TRUE | - | Wahab won the primary by 26 points |
| 17792 | pilot_disputed | V4 | - | PARTLY | - | Christian Menefee is a 37-year-old lawmaker |

## The 6 disputed claims, side by side

**21857** (2026-07-05): Paul Pelosi was involved in a hit-and-run incident on Friday in Napa County, California
- Arm L: **TRUE**. Fox News and ABC7 San Francisco both cite the Napa County Sheriff's Office: on Friday afternoon, July 3, 2026, Paul Pelosi, 86, hit an unoccupied parked car in Yountville, Napa County, and kept driving, and he faces a misdemeanor hit-and-run charge. Alcohol was ruled out, and ABC7 says the DA had not yet decided whether to file charges; I did not consult the sheriff's own statement directly. Key citation: https://www.foxnews.com/politics/paul-pelosi-86-faces-hit-run-charge-striking-parked-car-napa-county

**22996** (2026-07-14): Waze is receiving four new updates
- Arm L: **PARTLY**. Waze did announce a batch of new features on 2026-07-13, and Pocket-lint wrote them up on 2026-07-14 as "4 new Waze features." However, MacRumors and other coverage of Google's announcement count five (Gemini voice search, conversational reporting of road updates, personalized navigation, Less Chatty mode and motorcycle mode), so the number four looks wrong. Key citation: https://www.macrumors.com/2026/07/13/five-new-waze-features-rolling-out/

**20076** (2026-06-17): The B-52 plunged to the ground at a rate of nearly a mile a minute
- Arm L: **TRUE**. AP reporting, republished by PBS NewsHour and others on 2026-06-16, says limited tracking data showed the B-52 that crashed during a test flight at Edwards Air Force Base turned sharply and then plunged to the ground at nearly a mile a minute. The claim matches this reporting, which rests on flight tracking data. I did not find an official Air Force figure. Key citation: https://www.pbs.org/newshour/nation/b-52-on-test-flight-plunged-at-nearly-a-mile-a-minute-before-crashing-early-data-shows

**32395** (2026-10-02): The court determined the AI search issue is not an antitrust matter.
- Arm L: **UNRESOLVABLE**. My web searches failed because the search tool hit its usage limit, so I found no sources to check this claim against. The claim also doesn't name the court, case or AI search dispute, so I can't check it without more context. Key citation: none

**27471** (2026-08-21): Wahab won the primary by 26 points
- Arm L: **TRUE**. In the June 16, 2026 special primary for California's 14th District, Aisha Wahab got 42.8% (52,961 votes) to Melissa Hernandez's 16.8% (20,731), a margin of 26 points that NBC rounds to 43% vs. 17%. In the separate June 2 regular primary her margin was about 21 points (38.3% to 17.2%), but the claim fits the special primary that led to her Aug. 18 runoff win. Key citation: https://www.nbcnews.com/politics/2026-election/democrat-aisha-wahab-wins-special-election-eric-swalwells-former-calif-rcna350344

**17792** (2026-05-27): Christian Menefee is a 37-year-old lawmaker
- Arm L: **PARTLY**. Menefee is a lawmaker: he has been the U.S. Representative for Texas's 18th district since February 2, 2026, and Congress.gov lists his birth year as 1988. He was born on April 18, 1988, so he was 38 on the report date of 2026-05-27, not 37. Key citation: https://en.wikipedia.org/wiki/Christian_Menefee

Raw outputs: `data/adjudicator_followup/raw.jsonl` (gitignored). The configuration and design choice is Min's.

## Observations (written after the run, from the stored outputs; no further calls)

**The disputed claims.** These are the pilot's test of whether a primary figure wins over repeated reporting. Arm L resolved 5 of 6 on cited sources:
- **Menefee: PARTLY.** It used his birth date (1988-04-18), making him 38 on the report date, so the week-one denial had substance.
- **Wahab: TRUE.** It found 2 different primaries: the special primary, with a 26-point margin, and the regular primary, with a 21-point margin. Each earlier Sonar verdict had picked a different election.
- **Waze: PARTLY.** It found 5 features in Google's announcement, not 4.
- **Pelosi and the B-52: TRUE.**
- **The court ruling (32395): UNRESOLVABLE.** Its explanation says the search tool reached its usage limit, which was set to 3 searches in this arm, and the claim does not name the court.

None of these readings is ground truth. They are the adjudicator's cited reasoning, and they are what the human audit is for.

**The lean settings cost some resolution.**
- On the 8 claims module 1 ran at full settings, arm L agreed on 6. The other 2 (22737, 29676) were TRUE at full settings and UNRESOLVABLE at lean.
- Arm L returned 4 UNRESOLVABLE out of 20, at least 1 of them from the 3-search limit.
- Only 26 of 44 citations carried a date at lean settings, against 25 of 29 at full. Without `web_fetch`, publication dates are often missing, and taxonomy b (wrong-at-T0 against superseded) needs them.

**Cost, measured.**
- Arm L through the batch API: $0.089 per claim on average, $0.126 at most.
- Input tokens averaged 31k per claim even with 3 searches, so search results remain the driver.
- The batch finished in 2.7 minutes.
- **Arm F's batch cost is not measured.** Module 1 measured $0.23 per claim at full settings synchronously, so batch should land somewhere around half of that, plus undiscounted search fees. That is an estimate.

**Piece three engine total to date: $3.7030 of $50.**
