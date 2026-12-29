"""The simpler methods that Amends is compared with, and the slow method that supplies the truth.

Each one walks the same graph as the recall. Only the way it settles a step differs.
"""

import asyncio
from collections import Counter

from amends.recall.engine import Recall, Settled, _Job, _most_common
from amends.runtime.model import ModelRefused


class _Walk(Recall):
    async def _wave(self, number: int, steps: list[str]) -> None:
        prepared = [self._prepare(number, s) for s in steps]
        await self._settle(number, [p for p in prepared if isinstance(p, Settled)])
        jobs = [p for p in prepared if isinstance(p, _Job)]
        done = await asyncio.gather(*(self._one(number, j) for j in jobs))
        await self._settle(number, list(done))

    async def _one(self, wave: int, j: _Job) -> Settled:
        if not j.agent.tested:
            return await self._carry(wave, j)
        try:
            return await self.settle(wave, j)
        except ModelRefused as error:
            return Settled(j.step.id, wave, "cannot_replay", j.via, evidence={"why": str(error)})

    async def settle(self, wave: int, j: _Job) -> Settled:
        raise NotImplementedError

    def _changed(self, wave: int, j: _Job, outputs: list[dict], key: str, **evidence) -> Settled:
        same = [o for o in outputs if j.agent.key(o, j.new[0]) == key]
        outcome = j.agent.outcome(same[0], j.new[0]) if j.agent.outcome else None
        passed_on = _most_common([j.agent.pass_on(o, j.new[0]) for o in same])
        return Settled(j.step.id, wave, "changed", j.via, passed_on, outcome, {"clear": True, **evidence})


class RerunOnce(_Walk):
    """Run everything again once with the right text. Whatever differs is called changed."""

    async def settle(self, wave: int, j: _Job) -> Settled:
        outputs = await self.sampler.take(j.agent, *j.new, 1)
        key = j.agent.key(outputs[0], j.new[0])
        if key == j.hands.recorded:
            return Settled(j.step.id, wave, "unaffected", j.via)
        return self._changed(wave, j, outputs, key)


class NoControl(_Walk):
    """Five replays with the right text, majority wins, and no replay of the original world."""

    async def settle(self, wave: int, j: _Job) -> Settled:
        outputs = await self.sampler.take(j.agent, *j.new, 5)
        key = _top([j.agent.key(o, j.new[0]) for o in outputs])[0]
        if key == j.hands.recorded:
            return Settled(j.step.id, wave, "unaffected", j.via)
        return self._changed(wave, j, outputs, key)


class Truth(_Walk):
    """Many fresh replays of both worlds, with no shortcut and no significance test.

    A decision truly changed if the correction moved the most likely outcome, and the person did not already have
    the new one. If no outcome reaches 60% in one of the worlds, there is no single truth and the case is set aside.
    """

    N = 10

    async def settle(self, wave: int, j: _Job) -> Settled:
        new, old = await asyncio.gather(
            self.sampler.take(j.agent, *j.new, self.N), self.sampler.take(j.agent, *j.old, self.N)
        )
        a = _top([j.agent.key(o, j.new[0]) for o in new])
        b = _top([j.agent.key(o, j.old[0]) for o in old])
        shares = {"corrected": a[1] / self.N, "original": b[1] / self.N, "recorded_was_usual": b[0] == j.hands.recorded}
        moved = a[0] != b[0]
        if moved:
            out = self._changed(wave, j, new, a[0], **shares)
            if a[0] == j.hands.recorded:
                out.verdict, out.passed_on = "unaffected", None
        else:
            out = Settled(j.step.id, wave, "unaffected", j.via, evidence=shares)
        out.evidence["ambiguous"] = min(a[1], b[1]) < 0.6 * self.N
        return out


def _top(keys: list[str]) -> tuple[str, int]:
    counts = Counter(keys)
    best = min(counts, key=lambda k: (-counts[k], k))
    return best, counts[best]
