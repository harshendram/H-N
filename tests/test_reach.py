from hypothesis import given
from hypothesis import strategies as st

from amends.recall.reach import waves
from amends.world import Read


@given(st.lists(st.lists(st.integers(0, 200), max_size=4), max_size=30))
def test_every_step_comes_after_everything_it_read(links):
    names = [f"s{i}" for i in range(len(links))]
    reads = {name: [Read("x", "step", names[j % i]) for j in links[i]] if i else [] for i, name in enumerate(names)}
    place = {s: n for n, wave in enumerate(waves(names, reads)) for s in wave}
    assert set(place) == set(names)
    for name in names:
        for r in reads[name]:
            assert place[r.ref_id] < place[name]
