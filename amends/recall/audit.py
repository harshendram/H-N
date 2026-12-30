"""Checking the people we said were not affected.

1. Rebuild every recorded request in the ledger from its recorded reads. If the text matches exactly, nothing
   reached the agent outside the graph, so the graph cannot be missing a link.
2. Replay a random sample of the "unaffected" decisions in full, and give an upper limit for the share we missed.
3. Let a second, stronger model argue against the result and pick the decisions it would check. Replay those too.
"""

import asyncio
import random
from dataclasses import dataclass
from typing import Any

import asyncpg

from amends import ledger
from amends.agents.helpers import challenge_request
from amends.ledger import CannotRebuild
from amends.recall.engine import Correction, Settled
from amends.recall.replay import Sampler
from amends.recall.stats import permutation_p, upper_bound
from amends.recall.verdict import Hands
from amends.runtime.model import Answer, Model
from amends.world import World

FULL = 12  # answers per world


@dataclass
class Rebuilt:
    steps: int
    exact: int


async def rebuild(pool: asyncpg.Pool, world: World) -> Rebuilt:
    ids = [r["id"] for r in await pool.fetch("select id from steps where world = $1", world.name)]
    steps = await ledger.get_steps(pool, world.name, ids)
    reads = await ledger.reads_of(pool, world.name, ids)
    every = [r for rs in reads.values() for r in rs]
    sources = await ledger.sources_for(pool, world.name, every)
    passed_on = await ledger.passed_on_for(pool, world.name, every)
    exact = 0
    for i in ids:
        try:
            request = world.agents[steps[i].agent].request(ledger.fill(reads[i], sources, passed_on))
        except CannotRebuild:
            continue
        exact += request.hash == steps[i].request_hash
    return Rebuilt(len(ids), exact)


def untouched(world: World, steps: dict[str, ledger.Step], settled: dict[str, Settled]) -> list[str]:
    """Decisions that were tested and called unaffected. Steps with the same input need no check."""
    return sorted(
        s for s, r in settled.items() if r.verdict == "unaffected" and world.agents[steps[s].agent].outcome is not None
    )


async def check(
    pool: asyncpg.Pool,
    world: World,
    correction: Correction,
    sampler: Sampler,
    settled: dict[str, Settled],
    ids: list[str],
) -> list[dict[str, Any]]:
    """Replay these steps in full in both worlds. Returns the ones the recall got wrong."""
    steps = await ledger.get_steps(pool, world.name, ids)
    reads = await ledger.reads_of(pool, world.name, ids)
    every = [r for rs in reads.values() for r in rs]
    sources = await ledger.sources_for(pool, world.name, every)
    old = await ledger.passed_on_for(pool, world.name, every)
    new = {**old, **{s: r.passed_on for s, r in settled.items() if r.verdict in ("changed", "carried")}}
    fixed = {k: correction.apply(s) for k, s in sources.items()}
    missed = []

    async def one(i: str) -> None:
        agent = world.agents[steps[i].agent]
        before, after = ledger.fill(reads[i], sources, old), ledger.fill(reads[i], fixed, new)
        a, b = await asyncio.gather(
            sampler.take(agent, after, agent.request(after), FULL),
            sampler.take(agent, before, agent.request(before), FULL - 1),
        )
        recorded = agent.key(steps[i].output, before)
        hands = Hands(recorded, [agent.key(o, after) for o in a], [recorded, *(agent.key(o, before) for o in b)])
        p = permutation_p(hands.corrected, hands.control)
        if p <= 0.01 and hands.mode != recorded:
            missed.append({"step": i, "p": p, "should_be": hands.mode})

    await asyncio.gather(*(one(i) for i in ids))
    return missed


async def random_check(
    pool: asyncpg.Pool, world: World, correction: Correction, sampler: Sampler, settled: dict[str, Settled],
    *, size: int, seed: str,
) -> dict[str, Any]:  # fmt: skip
    steps = await ledger.get_steps(pool, world.name, list(settled))
    pile = untouched(world, steps, settled)
    chosen = random.Random(seed).sample(pile, min(size, len(pile)))
    missed = await check(pool, world, correction, sampler, settled, chosen)
    share = 0.0 if len(chosen) == len(pile) and not missed else upper_bound(len(missed), len(chosen))
    return {
        "pile": len(pile), "checked": len(chosen), "missed": missed,
        "upper_share": share, "upper_people": round(share * len(pile), 1),
    }  # fmt: skip


async def doubts(
    pool: asyncpg.Pool, model: Model, world: World, correction: Correction, settled: dict[str, Settled],
    *, title: str, seed: str, purpose: str, most: int, shown: int,
) -> tuple[int, list[dict[str, str]], Answer | None]:  # fmt: skip
    """A stronger model names the unaffected decisions that it finds hardest to believe."""
    steps = await ledger.get_steps(pool, world.name, list(settled))
    pile = untouched(world, steps, settled)
    pile = sorted(random.Random(f"{seed}/challenge").sample(pile, min(shown, len(pile))))
    if not pile:
        return 0, [], None
    texts = {
        r["hash"]: r["user"]
        for r in await pool.fetch(
            'select hash, "user" from requests where hash = any($1)', [steps[i].request_hash for i in pile]
        )
    }
    edit = correction.edits[0]
    before = await pool.fetchval(
        "select body from sources where world = $1 and id = $2 and version = $3",
        world.name,
        edit.source_id,
        edit.version,
    )
    # The end of each request holds the facts of the case; the beginning is the policy that all of them share.
    decisions = [(i, f"{texts[steps[i].request_hash][-650:]}\nDecided: {world.label(steps[i].outcome)}") for i in pile]
    answer = await model.answer(challenge_request(title, before, edit.body, decisions, most), purpose=purpose)
    picks = {p["number"]: p["reason"] for p in answer.output["picks"] if 0 <= p["number"] < len(pile)}
    return len(pile), [{"step": pile[n], "reason": r} for n, r in list(picks.items())[:most]], answer


async def challenge(
    pool: asyncpg.Pool, model: Model, world: World, correction: Correction, sampler: Sampler, settled: dict[str, Settled],
    *, title: str, seed: str, most: int = 10, shown: int = 120,
) -> dict[str, Any]:  # fmt: skip
    """The picks are replayed in full, so the stronger model cannot simply assert that the result is wrong."""
    number, picked, _ = await doubts(
        pool, model, world, correction, settled, title=title, seed=seed, purpose=sampler.purpose, most=most, shown=shown
    )
    missed = await check(pool, world, correction, sampler, settled, [p["step"] for p in picked])
    return {"shown": number, "missed": missed, "picked": picked}
