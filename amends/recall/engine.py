"""The recall. Plain code decides everything here; models only answer the questions they are asked.

Wave by wave, each reached step is asked again in two worlds: the corrected one and the original one. A step
whose input did not change costs nothing and stops the spread. The run is a pure function of the ledger and
the stored answers, so running it again after a crash gives the same result.
"""

import asyncio
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import asyncpg

from amends import ledger
from amends.canonical import stable
from amends.ledger import CannotRebuild
from amends.recall import reach
from amends.recall.replay import Sampler
from amends.recall.stats import benjamini_hochberg, permutation_p
from amends.recall.verdict import DEFAULT, Hands, Rules, first_look, later_look
from amends.runtime.model import ModelRefused
from amends.world import Agent, Read, Request, Slots, Source, World


@dataclass(frozen=True)
class Edit:
    source_id: str
    version: int
    body: str
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Correction:
    """One or more sources with their right text."""

    edits: tuple[Edit, ...]

    @staticmethod
    def of(data: dict[str, Any]) -> "Correction":
        return Correction(tuple(Edit(**e) for e in data["edits"]))

    @property
    def keys(self) -> set[tuple[str, int | None]]:
        return {(e.source_id, e.version) for e in self.edits}

    def apply(self, source: Source) -> Source:
        for e in self.edits:
            if (source.id, source.version) == (e.source_id, e.version):
                return Source(source.id, source.version, source.kind, source.title, e.body, e.params)
        return source


@dataclass
class Settled:
    step_id: str
    wave: int
    verdict: str
    via: str
    passed_on: Any = None
    outcome: dict[str, Any] | None = None
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass
class _Job:
    """One step that has to be asked again."""

    step: ledger.Step
    agent: Agent
    via: str
    old: tuple[Slots, Request]
    new: tuple[Slots, Request]
    hands: Hands
    answers: list[dict[str, Any]] = field(default_factory=list)  # corrected world, in order
    p: float | None = None


Report = Callable[[list[Settled]], Awaitable[None]]


async def _ignore(_: list[Settled]) -> None:
    pass


class Recall:
    def __init__(
        self, pool: asyncpg.Pool, world: World, correction: Correction, sampler: Sampler,
        *, subjects: list[str] | None = None, rules: Rules = DEFAULT, report: Report = _ignore,
    ) -> None:  # fmt: skip
        self.pool, self.world, self.correction, self.sampler = pool, world, correction, sampler
        self.subjects, self.rules, self.report = subjects, rules, report
        self.settled: dict[str, Settled] = {}
        self.new_passed_on: dict[str, Any] = {}

    async def run(self) -> dict[str, Settled]:
        c = self.correction
        steps = await reach.reached(self.pool, self.world.name, c.keys, self.subjects)
        self.reads = await ledger.reads_of(self.pool, self.world.name, steps)
        self.steps = await ledger.get_steps(self.pool, self.world.name, steps)
        every = [r for reads in self.reads.values() for r in reads]
        self.sources = await ledger.sources_for(self.pool, self.world.name, every)
        self.fixed = {k: c.apply(s) for k, s in self.sources.items()}
        self.old_passed_on = await ledger.passed_on_for(self.pool, self.world.name, every)
        self.read_later = {r.ref_id for r in every if r.kind == "step"}
        for number, wave in enumerate(reach.waves(steps, self.reads), 1):
            await self._wave(number, wave)
        return self.settled

    async def _settle(self, wave: int, done: list[Settled]) -> None:
        for s in done:
            self.settled[s.step_id] = s
            if s.verdict in ("changed", "carried"):
                self.new_passed_on[s.step_id] = s.passed_on
        if done:
            await self.report(sorted(done, key=lambda s: s.step_id))

    def _prepare(self, wave: int, step_id: str) -> Settled | _Job:
        step, reads = self.steps[step_id], self.reads[step_id]
        agent = self.world.agents[step.agent]
        via = self._via(step, reads)
        lost = [r.ref_id for r in reads if r.kind == "step" and self._verdict(r) == "cannot_replay"]
        if lost:
            return Settled(step_id, wave, "cannot_replay", via, evidence={"why": f"depends on {lost[0]}"})
        try:
            old = ledger.fill(reads, self.sources, self.old_passed_on)
            before = agent.request(old)
            if before.hash != step.request_hash:
                raise CannotRebuild("the recorded request cannot be rebuilt exactly")
            new = ledger.fill(reads, self.fixed, {**self.old_passed_on, **self.new_passed_on})
            after = agent.request(new)
        except CannotRebuild as error:
            return Settled(step_id, wave, "cannot_replay", via, evidence={"why": str(error)})
        if after.hash == before.hash:
            return Settled(step_id, wave, "same_input", via)
        recorded = agent.key(step.output, old)
        return _Job(step, agent, via, (old, before), (new, after), Hands(recorded, [], [recorded]))

    def _via(self, step: ledger.Step, reads: list[Read]) -> str:
        """How the correction reached this step: "direct" within its own case, "knock_on" only from another case.

        A case often has several steps. If its first step read the wrong document, all its later steps are direct too.
        When both are true we say direct, so that harm which travelled is never overstated.
        """
        if any((r.ref_id, r.ref_version) in self.correction.keys for r in reads if r.kind == "source"):
            return "direct"
        before = [self.settled[r.ref_id] for r in reads if r.kind == "step" and r.ref_id in self.settled]
        moved = [s for s in before if s.verdict in ("changed", "carried", "cannot_replay")] or before
        own = any(s.via == "direct" and self.steps[s.step_id].case_id == step.case_id for s in moved)
        return "direct" if own else "knock_on"

    def _verdict(self, read: Read) -> str | None:
        done = self.settled.get(read.ref_id)
        return done.verdict if done else None

    async def _wave(self, number: int, steps: list[str]) -> None:
        prepared = [self._prepare(number, s) for s in steps]
        await self._settle(number, [p for p in prepared if isinstance(p, Settled)])
        jobs = [p for p in prepared if isinstance(p, _Job)]
        texts = [j for j in jobs if not j.agent.tested]
        open_jobs = [j for j in jobs if j.agent.tested]
        tests = len(open_jobs)  # every tested step counts, also those that stop at the first look
        # The first look needs no comparison with other steps, so each step can stop as soon as its answers are in.
        *firsts, carried = await asyncio.gather(
            *(self._first(number, j) for j in open_jobs), asyncio.gather(*(self._carry(number, j) for j in texts))
        )
        await self._settle(number, list(carried))
        open_jobs = [j for left in firsts for j in left]
        for i, look in enumerate(self.rules.looks):
            if not open_jobs:
                return
            open_jobs = await self._collect(number, open_jobs, look.corrected, look.control)
            for j in open_jobs:
                j.p = permutation_p(j.hands.corrected, j.hands.control)
            others = [1.0] * (tests - len(open_jobs))
            cut = benjamini_hochberg([j.p for j in open_jobs] + others, look.q)
            last = i == len(self.rules.looks) - 1
            open_jobs = await self._decide(
                number,
                open_jobs,
                lambda h, cut=cut, last=last: later_look(
                    h, real=permutation_p(h.corrected, h.control) <= cut, last=last, rules=self.rules
                ),
            )

    async def _first(self, wave: int, j: _Job) -> list[_Job]:
        return await self._decide(wave, await self._collect(wave, [j], self.rules.first, 1), first_look)

    async def _collect(self, wave: int, jobs: list[_Job], corrected: int, control: int) -> list[_Job]:
        """Bring every job up to the wanted number of answers. Jobs the model refuses go to a person."""

        async def fill(j: _Job) -> Settled | None:
            try:
                new, old = await asyncio.gather(
                    self.sampler.take(j.agent, *j.new, corrected), self.sampler.take(j.agent, *j.old, control - 1)
                )
            except ModelRefused as error:
                return Settled(j.step.id, wave, "cannot_replay", j.via, evidence={"why": str(error)})
            j.answers = new
            j.hands.corrected = [j.agent.key(o, j.new[0]) for o in new]
            j.hands.control = [j.hands.recorded, *(j.agent.key(o, j.old[0]) for o in old)]
            return None

        results = await asyncio.gather(*(fill(j) for j in jobs))
        await self._settle(wave, [r for r in results if r])
        return [j for j, r in zip(jobs, results, strict=True) if r is None]

    async def _decide(self, wave: int, jobs: list[_Job], rule: Callable[[Hands], str | None]) -> list[_Job]:
        done, still = [], []
        for j in jobs:
            verdict = rule(j.hands)
            if verdict is None:
                still.append(j)
                continue
            result = Settled(j.step.id, wave, verdict, j.via, evidence=_evidence(j))
            if verdict == "changed":
                mode = j.hands.mode
                same = [o for o, k in zip(j.answers, j.hands.corrected, strict=True) if k == mode]
                result.passed_on = _most_common([j.agent.pass_on(o, j.new[0]) for o in same])
                if j.agent.outcome:
                    result.outcome = j.agent.outcome(same[0], j.new[0])
                result.evidence["clear"] = j.hands.clear
            done.append(result)
        await self._settle(wave, done)
        return still

    async def _carry(self, wave: int, j: _Job) -> Settled:
        """New free text. It is written only if someone reads it later."""
        if j.step.id not in self.read_later:
            return Settled(
                j.step.id, wave, "carried", j.via, j.step.passed_on, evidence={"why": "nobody read it later"}
            )
        try:
            answer = (await self.sampler.take(j.agent, *j.new, 1))[0]
        except ModelRefused as error:
            return Settled(j.step.id, wave, "cannot_replay", j.via, evidence={"why": str(error)})
        return Settled(j.step.id, wave, "carried", j.via, j.agent.pass_on(answer, j.new[0]))


def _evidence(j: _Job) -> dict[str, Any]:
    return {
        "recorded": j.hands.recorded,
        "corrected": dict(Counter(j.hands.corrected)),
        "control": dict(Counter(j.hands.control)),
        "p": j.p,
        "requests": [j.old[1].hash, j.new[1].hash],
    }


def _most_common(values: list[Any]) -> Any:
    counts = Counter(stable(v) for v in values)
    best = min(counts, key=lambda k: (-counts[k], k))
    return next(v for v in values if stable(v) == best)
