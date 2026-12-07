# Labeling: `link_pairs_t030_n50.csv`

For each of the 50 rows, read `cluster_claims` (the cluster's top 3 claims), then the linked article (`linked_title` and `linked_summary`). Fill `same_story` with `yes` or `no`. Do not leave any blank.

**The question:** does the linked article report on at least one of the cluster's claims, by confirming, contradicting or updating it?

- **yes:** it covers the same event the claims describe. Different wording, angle, emphasis or outlet does not matter. A follow-up with new facts about that same event is yes.
- **no:** it is about a different event, even when the topic, people, place and storyline are the same. A later, separate development of the same conflict, outbreak or negotiation is no.
- **Not "same article".** Duplicates are not the point; a different outlet's own report on the same event is a yes.
- If the summary is too thin to tell, decide from what is written, not from what you remember about the events. Unsure leans no.

`t0_title_nearest` and `t0_summary` show the closest article the claim was originally scored on, for context. Distances are deliberately not shown. Labels are final once the file is returned. Acceptance is at least 45 of 50 `yes` (`specs/capture-spec.md`, amendment 3).
