"""Aggregate paired, single-target searches without publishing the private trials.

A rank is 1–5 or None when the target was missing. Counts are the number of
results actually returned, capped at five. A missing target scores zero for
reciprocal rank and ranks below fifth for the paired comparisons.
"""

from math import fsum


_GROUPS = ("appearance", "ocr")
_MISS = 6


def _result(row, arm):
    count = row.get(arm + "_count")
    rank = row.get(arm, 0)  # A missing field is an error, unlike an explicit None.
    if type(count) is not int or not 0 <= count <= 5:
        raise ValueError("Each result count must be an integer from zero through five")
    if rank is not None and (type(rank) is not int or not 1 <= rank <= count):
        raise ValueError("Each target rank must be within the results or explicitly absent")
    return (rank if rank is not None else _MISS), count


def _metrics(results):
    n = len(results)
    first = sum(rank == 1 for rank, _ in results)
    empty = sum(count == 0 for _, count in results)
    reciprocal = fsum(1 / rank for rank, _ in results if rank != _MISS)
    return {
        "hit_at_1": first,
        "hit_at_5": sum(rank != _MISS for rank, _ in results),
        "mrr_at_5": round(reciprocal / n, 4) if n else 0.0,
        "zero_results": empty,
        "wrong_first": n - first - empty,
    }


def _paired(trials):
    ranks = [(before[0], after[0]) for before, after in trials]
    return {
        "queries": len(trials),
        "before": _metrics([before for before, _ in trials]),
        "after": _metrics([after for _, after in trials]),
        "first_gained": sum(a > 1 and b == 1 for a, b in ranks),
        "first_lost": sum(a == 1 and b > 1 for a, b in ranks),
        "top5_gained": sum(a == _MISS and b < _MISS for a, b in ranks),
        "top5_lost": sum(a < _MISS and b == _MISS for a, b in ranks),
        "improved": sum(b < a for a, b in ranks),
        "same": sum(b == a for a, b in ranks),
        "worse": sum(b > a for a, b in ranks),
    }


def summarize(rows):
    """Return fixed groups of aggregate numbers. Never echo private fields or values."""
    groups = {name: [] for name in _GROUPS}
    for row in rows:
        group = row.get("group") if isinstance(row, dict) else None
        if type(group) is not str or group not in _GROUPS:
            raise ValueError("Each search must belong to the appearance or ocr group")
        groups[group].append((_result(row, "before"), _result(row, "after")))
    return {
        "appearance": _paired(groups["appearance"]),
        "ocr": _paired(groups["ocr"]),
        "overall": _paired(groups["appearance"] + groups["ocr"]),
    }
