"""Agreement between the week-one tier's implied stance and the T1 Sonar verdict (brief amendment 2)."""

IMPLIED = {"V1": "confirmed", "V2": "confirmed", "V4": "denied"}


def agrees(t0_tier: str, t1_sonar_verdict: str) -> bool:
    """True when T1 Sonar returns the verdict the T0 tier implies. Uncertain, error and the opposite verdict disagree."""
    return IMPLIED.get(t0_tier) == t1_sonar_verdict
