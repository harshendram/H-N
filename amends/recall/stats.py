"""The three pieces of statistics that a recall needs, computed exactly."""

from collections import Counter
from collections.abc import Hashable, Sequence
from functools import lru_cache
from math import comb


def permutation_p(a: Sequence[Hashable], b: Sequence[Hashable], *, most: int = 6) -> float:
    """How surprising is the gap between two sets of answers, if both come from the same source?

    Exact permutation test on the total variation distance. Rare answers are merged into one group. The
    merge looks only at the combined counts, so the test stays exact.
    """
    ca, cb = Counter(a), Counter(b)
    pooled = sorted((ca + cb).items(), key=lambda kv: (-kv[1], str(kv[0])))
    top = [k for k, _ in pooled[: most - 1]]
    xs = [ca[k] for k in top]
    totals = [ca[k] + cb[k] for k in top]
    xs.append(len(a) - sum(xs))
    totals.append(len(a) + len(b) - sum(totals))
    return _exact(tuple(xs), tuple(totals))


@lru_cache(maxsize=50_000)
def _exact(xs: tuple[int, ...], totals: tuple[int, ...]) -> float:
    n, m = sum(xs), sum(totals) - sum(xs)

    def gap(x: int, t: int) -> int:  # |x/n - (t-x)/m| in whole numbers
        return abs(x * m - (t - x) * n)

    seen = sum(gap(x, t) for x, t in zip(xs, totals, strict=True))
    hits = 0

    def walk(i: int, left: int, ways: int, total: int) -> None:
        nonlocal hits
        if i == len(totals) - 1:
            if left <= totals[i] and total + gap(left, totals[i]) >= seen:
                hits += ways * comb(totals[i], left)
            return
        for x in range(min(left, totals[i]) + 1):
            walk(i + 1, left - x, ways * comb(totals[i], x), total + gap(x, totals[i]))

    walk(0, n, 1, 0)
    return hits / comb(n + m, n)


def benjamini_hochberg(p_values: Sequence[float], q: float) -> float:
    """The largest p-value that may be called real while keeping the false discovery rate at q (0 if none)."""
    cut = 0.0
    for rank, p in enumerate(sorted(p_values), 1):
        if p <= q * rank / len(p_values):
            cut = p
    return cut


def upper_bound(misses: int, n: int, confidence: float = 0.95) -> float:
    """Exact one-sided Clopper-Pearson upper limit for a share, after seeing `misses` in `n`."""
    if n == 0 or misses >= n:
        return 1.0
    low, high = misses / n, 1.0
    for _ in range(60):
        mid = (low + high) / 2
        tail = sum(comb(n, i) * mid**i * (1 - mid) ** (n - i) for i in range(misses + 1))
        low, high = (mid, high) if tail > 1 - confidence else (low, mid)
    return high
