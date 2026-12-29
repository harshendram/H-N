"""Which steps could a wrong source have touched, and in what order must they be replayed?"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

from amends.world import Read

# Everything that read a corrected source, then everything that read those steps, and so on. `union` removes repeats.
_REACH = """
with recursive hit(step_id) as (
  select r.step_id from reads r join unnest($2::text[], $3::int[]) as e(id, version)
    on r.world = $1 and r.kind = 'source' and r.ref_id = e.id and r.ref_version = e.version
  union
  select r.step_id from reads r join hit h on r.world = $1 and r.kind = 'step' and r.ref_id = h.step_id
)
select h.step_id from hit h join steps s on s.world = $1 and s.id = h.step_id
where $4::text[] is null or s.subject_id = any($4)
"""


async def reached(pool: Any, world: str, keys: set[tuple[str, int]], subjects: list[str] | None) -> list[str]:
    ids, versions = zip(*sorted(keys), strict=True)
    return [r["step_id"] for r in await pool.fetch(_REACH, world, list(ids), list(versions), subjects)]


def waves(steps: Iterable[str], reads: Mapping[str, list[Read]]) -> list[list[str]]:
    """Group the steps so that each one comes after every reached step it reads."""
    inside = set(steps)
    waiting = {s: {r.ref_id for r in reads[s] if r.kind == "step"} & inside for s in inside}
    readers: dict[str, set[str]] = defaultdict(set)
    for step, needs in waiting.items():
        for need in needs:
            readers[need].add(step)
    out: list[list[str]] = []
    ready = sorted(s for s, needs in waiting.items() if not needs)
    while ready:
        out.append(ready)
        following = set()
        for done in ready:
            for reader in readers[done]:
                waiting[reader].discard(done)
                if not waiting[reader]:
                    following.add(reader)
        ready = sorted(following)
    if sum(map(len, out)) != len(inside):
        raise ValueError("the ledger contains a cycle")
    return out
