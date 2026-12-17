"""Value-by-value comparison of a stored result with its replay.

A replay may only be reported as verified for evidence it actually compared. Two
rules follow from that:

- a value present on one side and missing on the other is a mismatch, never a
  zero difference;
- every disagreement is recorded by name, so a failed replay says what differed.
"""

from __future__ import annotations

import math
from typing import Any, List, Optional, Sequence


def _finite_or_none(value: Any) -> Optional[float]:
    """Stored results serialise NaN and infinity as null, so treat them alike here."""
    if value is None:
        return None
    number = float(value)
    return number if math.isfinite(number) else None


class ParityCheck:
    """Accumulates differences between stored and replayed values."""

    def __init__(self, tolerance: float) -> None:
        self.tolerance = tolerance
        self.max_diff = 0.0
        self.mismatches: List[str] = []
        #: True once a value is missing on one side. No tolerance can excuse that.
        self.has_missing_value = False

    def number(self, label: str, original: Any, replayed: Any) -> bool:
        orig, rep = _finite_or_none(original), _finite_or_none(replayed)
        if orig is None and rep is None:
            return True
        if orig is None or rep is None:
            self.has_missing_value = True
            self.mismatches.append(f"{label}: missing value (orig={orig}, replay={rep})")
            return False
        diff = abs(orig - rep)
        self.max_diff = max(self.max_diff, diff)
        if diff > self.tolerance:
            self.mismatches.append(
                f"{label}: diff={diff:.3e} > tol={self.tolerance:.1e} (orig={orig}, replay={rep})"
            )
            return False
        return True

    def interval(self, label: str, original: Optional[Sequence[Any]], replayed: Optional[Sequence[Any]]) -> bool:
        orig = list(original) if original is not None else [None, None]
        rep = list(replayed) if replayed is not None else [None, None]
        if len(orig) != len(rep):
            self.has_missing_value = True
            self.mismatches.append(f"{label}: length differs (orig={len(orig)}, replay={len(rep)})")
            return False
        results = [self.number(f"{label}[{i}]", a, b) for i, (a, b) in enumerate(zip(orig, rep))]
        return all(results)

    def same(self, label: str, original: Any, replayed: Any) -> bool:
        if original != replayed:
            self.mismatches.append(f"{label}: orig={original} vs replay={replayed}")
            return False
        return True
