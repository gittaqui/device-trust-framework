"""Research-only deterministic operating-point selection; no production changes."""
from fractions import Fraction
from math import isfinite


def select_threshold(rows, target, floor=0.0):
    """Rows are (unrounded score, safe label, gate eligibility).

    Return highest feasible threshold in [floor, 1], or None.
    All safe rows, including gated rows, count in the denominator.
    """
    target = Fraction(str(target))
    if not 0 <= target <= 1 or not 0 <= floor <= 1:
        raise ValueError('invalid target or floor')
    rows = list(rows)
    if any(not isfinite(s) or not 0 <= s <= 1 for s, _, _ in rows):
        raise ValueError('invalid score')
    n = sum(bool(safe) for _, safe, _ in rows)
    if not n:
        raise ValueError('no safe observations')
    if target == 0:
        return 1.0
    k = (n * target.numerator + target.denominator - 1) // target.denominator
    eligible = sorted((s for s, safe, ok in rows if safe and ok and s >= floor), reverse=True)
    return eligible[k-1] if len(eligible) >= k else None
