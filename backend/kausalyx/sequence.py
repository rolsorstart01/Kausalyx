"""Per-collector sequence bookkeeping shared by the normaliser and the anomaly scorer.

Collectors number their events per stream. A jump in the number means events are
missing *so far*; they may still arrive late (out-of-order delivery). The ledger
remembers which numbers are outstanding so a late arrival is reconciled instead of
the gap being reported as permanent loss.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field

MAX_OUTSTANDING = 10_000  # per stream; oldest outstanding numbers are forgotten beyond this


@dataclass
class StreamState:
    high: int | None = None
    outstanding: list[int] = field(default_factory=list)  # sorted missing sequence numbers
    late_filled: int = 0
    gaps_reported: int = 0


class SequenceLedger:
    def __init__(self) -> None:
        self.streams: dict[str, StreamState] = {}

    def observe(self, stream: str, seq: int) -> tuple[str, int]:
        """Record one sequence number.

        Returns (kind, n): ("in_order", 0), ("gap", missing_count), ("late_fill", 0) when it
        fills an outstanding gap, or ("stale", 0) for a number already seen or long forgotten.
        """
        s = self.streams.setdefault(stream, StreamState())
        if s.high is None:
            s.high = seq
            return "in_order", 0
        if seq == s.high + 1:
            s.high = seq
            return "in_order", 0
        if seq > s.high + 1:
            missing = seq - s.high - 1
            # shortcut: a huge jump (collector restart) is recorded as a count, not enumerated
            s.outstanding.extend(range(s.high + 1, seq) if missing <= MAX_OUTSTANDING else ())
            if len(s.outstanding) > MAX_OUTSTANDING:
                del s.outstanding[: len(s.outstanding) - MAX_OUTSTANDING]
            s.high = seq
            s.gaps_reported += 1
            return "gap", missing
        i = bisect.bisect_left(s.outstanding, seq)
        if i < len(s.outstanding) and s.outstanding[i] == seq:
            s.outstanding.pop(i)
            s.late_filled += 1
            return "late_fill", 0
        return "stale", 0

    def missing_between(self, stream: str, lo: int, hi: int) -> bool:
        """True if any number strictly between lo and hi is still outstanding."""
        s = self.streams.get(stream)
        if s is None or hi - lo <= 1:
            return False
        i = bisect.bisect_right(s.outstanding, lo)
        return i < len(s.outstanding) and s.outstanding[i] < hi
