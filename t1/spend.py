"""Spend safeguards for the study's paid modules (docs/BRIEF.md amendment 4).

- A ledger of every paid call, persisted in data/spend_ledger.json, so the totals survive restarts.
- A gate before every chunk: refuse if (total + the chunk's worst case) would pass the ceiling.
- A checkpoint: once the total reaches the checkpoint, the run pauses until Min approves, which he
  does by creating data/CHECKPOINT_APPROVED_<amount>.
- A kill switch: if data/STOP exists, the next gate refuses.
The provider-side hard limit (an Anthropic Console workspace spend limit and a dedicated key) sits
outside this code and is the backstop if anything here fails.
"""

import json
import time
from pathlib import Path

STUDY = Path(__file__).resolve().parent.parent
DATA = STUDY / "data"
LEDGER = DATA / "spend_ledger.json"
STOP_FILE = DATA / "STOP"

PRIOR_PIECE_SPEND = 5.8669   # verify pilot, module 1, module 1b, module 2, before the ledger existed
STUDY_CEILING = 40.00        # study run (after the freeze), inside the $50 piece cap
CHECKPOINT = 30.00           # 75% of the ceiling
PIECE_CAP = 50.00


class SpendStop(Exception):
    """The gate refused: ceiling, piece cap, checkpoint not yet approved, or kill switch."""


class Ledger:
    def __init__(self, module: str, path: Path = LEDGER):
        self.module, self.path = module, path
        self.entries = json.loads(path.read_text()) if path.exists() else []

    def study_total(self) -> float:
        return round(sum(e["usd"] for e in self.entries), 6)

    def piece_total(self) -> float:
        return round(PRIOR_PIECE_SPEND + self.study_total(), 6)

    def record(self, item: str, usd: float, note: str = "") -> None:
        self.entries.append(dict(module=self.module, item=item, usd=round(usd, 6), note=note,
                                 at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())))
        DATA.mkdir(exist_ok=True)
        self.path.write_text(json.dumps(self.entries, indent=1))

    def reconcile(self, records: list[dict]) -> int:
        """Add ledger entries for output records whose cost was never recorded (a crash between the 2 writes)."""
        have = {e["item"] for e in self.entries if e["module"] == self.module}
        added = 0
        for r in records:
            item = f"claim {r['claim_id']}"
            if item not in have:
                self.record(item, r.get("usd", 0.0), note="reconciled from output")
                added += 1
        return added

    def gate(self, worst_case_usd: float, what: str) -> None:
        """Raise SpendStop unless it is safe to start a call or chunk whose worst-case cost is given."""
        total = self.study_total()
        if STOP_FILE.exists():
            raise SpendStop(f"kill switch {STOP_FILE} present before {what}")
        if total + worst_case_usd > STUDY_CEILING:
            raise SpendStop(f"ceiling: ${total:.2f} spent + ${worst_case_usd:.2f} worst case for {what} > ${STUDY_CEILING:.2f}")
        if self.piece_total() + worst_case_usd > PIECE_CAP:
            raise SpendStop(f"piece cap: ${self.piece_total():.2f} + ${worst_case_usd:.2f} > ${PIECE_CAP:.2f}")
        approved = (DATA / f"CHECKPOINT_APPROVED_{int(CHECKPOINT)}").exists()
        if total >= CHECKPOINT and not approved:
            raise SpendStop(f"checkpoint: ${total:.2f} spent reaches ${CHECKPOINT:.2f}; paused for Min's review "
                            f"(approve by creating data/CHECKPOINT_APPROVED_{int(CHECKPOINT)})")


# Worst-case cost per adjudicated claim under the frozen per-call limits, through batch
# ($2 per MTok input, $10 per MTok output): 5 searches at $0.01, about 100k input tokens
# (5 search result sets plus 2 fetches at 8k), and 16k output tokens.
WORST_ADJ_USD = 0.05 + 100_000 * 2.0 / 1e6 + 16_000 * 10.0 / 1e6   # = $0.41
WORST_SONAR_USD = 0.01
ADJ_CHUNK = 25
