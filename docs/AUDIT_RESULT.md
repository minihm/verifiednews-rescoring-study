# Module 7: human audit result

**PASS:** the adjudicator and the auditor agree on the hold-up outcome for 47 of 50 cases (gate 45). Same exact label: 47 of 50.

| Audit ID | Stratum | Adjudicator | Auditor | Same outcome |
|---|---|---|---|---|
| A001 | V2_sonar | TRUE | TRUE | yes |
| A002 | V2_mechanical | UNRESOLVABLE | UNRESOLVABLE | yes |
| A003 | V4 | TRUE | TRUE | yes |
| A004 | V4 | TRUE | TRUE | yes |
| A005 | V2_mechanical | TRUE | TRUE | yes |
| A006 | V1 | UNRESOLVABLE | UNRESOLVABLE | yes |
| A007 | V2_mechanical | TRUE | TRUE | yes |
| A008 | V2_mechanical | TRUE | TRUE | yes |
| A009 | V1 | TRUE | TRUE | yes |
| A010 | V2_mechanical | UNRESOLVABLE | UNRESOLVABLE | yes |
| A011 | V2_mechanical | FALSE | FALSE | yes |
| A012 | V2_sonar | TRUE | TRUE | yes |
| A013 | V2_sonar | TRUE | TRUE | yes |
| A014 | V4 | TRUE | TRUE | yes |
| A015 | V4 | PARTLY | PARTLY | yes |
| A016 | V4 | TRUE | TRUE | yes |
| A017 | V1 | TRUE | TRUE | yes |
| A018 | V1 | TRUE | TRUE | yes |
| A019 | V1 | TRUE | TRUE | yes |
| A020 | V1 | TRUE | TRUE | yes |
| A021 | V2_sonar | TRUE | TRUE | yes |
| A022 | V4 | TRUE | TRUE | yes |
| A023 | V4 | TRUE | TRUE | yes |
| A024 | V4 | TRUE | TRUE | yes |
| A025 | V4 | UNRESOLVABLE | TRUE | no |
| A026 | V4 | TRUE | TRUE | yes |
| A027 | V2_mechanical | TRUE | TRUE | yes |
| A028 | V1 | TRUE | TRUE | yes |
| A029 | V2_sonar | UNRESOLVABLE | TRUE | no |
| A030 | V4 | TRUE | TRUE | yes |
| A031 | V4 | TRUE | TRUE | yes |
| A032 | V2_sonar | TRUE | TRUE | yes |
| A033 | V4 | TRUE | TRUE | yes |
| A034 | V1 | TRUE | TRUE | yes |
| A035 | V4 | TRUE | TRUE | yes |
| A036 | V2_mechanical | TRUE | TRUE | yes |
| A037 | V4 | TRUE | TRUE | yes |
| A038 | V4 | FALSE | FALSE | yes |
| A039 | V2_sonar | PARTLY | PARTLY | yes |
| A040 | V1 | TRUE | TRUE | yes |
| A041 | V4 | TRUE | TRUE | yes |
| A042 | V4 | TRUE | TRUE | yes |
| A043 | V4 | TRUE | TRUE | yes |
| A044 | V2_sonar | TRUE | TRUE | yes |
| A045 | V4 | TRUE | TRUE | yes |
| A046 | V4 | TRUE | TRUE | yes |
| A047 | V4 | TRUE | PARTLY | no |
| A048 | V2_mechanical | TRUE | TRUE | yes |
| A049 | V4 | UNRESOLVABLE | UNRESOLVABLE | yes |
| A050 | V1 | TRUE | TRUE | yes |

**Auditor:** Claude Fable 5.1 (`claude-fable-5-1`), run as a Claude Code subagent, under the freeze amendment of 2026-10-09. It was blind to the adjudicator's label, explanation and source stances. The wording "Min" in the scorer's template was replaced by "the auditor" (a formatting change permitted by `specs/07-human-audit.md` §6).

**Blinding check:**
- The subagent's tool log shows 1 local file read, of its input file only.
- The rest were 1 `ToolSearch` (loading the web tool definitions), 74 `WebFetch` and 13 `WebSearch` calls.
- No other local file was opened.
- All 50 claim echoes matched the sheet.

**Limit:** the adjudicator and the auditor are both Claude models. A PASS shows that 2 Claude models agree on the evidence, not agreement with an independent or human ground truth.
