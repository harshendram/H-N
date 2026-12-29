from itertools import combinations

from hypothesis import given, settings
from hypothesis import strategies as st

from amends.recall.stats import benjamini_hochberg, permutation_p, upper_bound


def brute(a, b):
    """Every possible way to split the pooled answers into two groups."""
    pool, n, m = [*a, *b], len(a), len(b)
    kinds = set(pool)

    def gap(chosen):
        left = [pool[i] for i in chosen]
        right = [pool[i] for i in range(n + m) if i not in chosen]
        return sum(abs(left.count(k) * m - right.count(k) * n) for k in kinds)

    seen = gap(set(range(n)))
    splits = [gap(set(c)) for c in combinations(range(n + m), n)]
    return sum(g >= seen for g in splits) / len(splits)


answers = st.lists(st.sampled_from("ABC"), min_size=2, max_size=5)


@settings(max_examples=60, deadline=None)
@given(answers, answers)
def test_permutation_test_matches_brute_force(a, b):
    assert abs(permutation_p(a, b) - brute(a, b)) < 1e-12


def test_known_values():
    assert abs(permutation_p("AAAAA", "BBBBB") - 2 / 252) < 1e-12
    assert permutation_p("AAAA", "AAAA") == 1.0
    assert abs(upper_bound(0, 30) - (1 - 0.05 ** (1 / 30))) < 1e-9


@given(st.lists(st.floats(0, 1), min_size=1, max_size=40))
def test_benjamini_hochberg_cut_satisfies_its_definition(ps):
    cut = benjamini_hochberg(ps, 0.05)
    called = sum(p <= cut for p in ps) if cut else 0
    assert cut <= 0.05 * max(called, 1) / len(ps)
