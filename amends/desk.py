"""Running agents so that their decisions can be recalled later. This is all that a team of agents has to use.

    desk = Desk(pool, WORLD, model)
    await desk.publish(POLICY)
    await desk.open("order-17", "ana", "Ana Silva")
    await desk.step("clerk", "order-17", [Read("policy", "source", POLICY.id, 1), ...])

An agent gets data only through its reads, and the reads are saved together with the answer. That is why a recall can
later follow a wrong document to every decision it touched. See examples/refunds.py.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import asyncpg

from amends import ledger
from amends.runtime.ask import ask
from amends.runtime.model import Model
from amends.world import Read, Source, World


class Desk:
    def __init__(self, pool: asyncpg.Pool, world: World, model: Model, *, purpose: str = "build") -> None:
        self.pool, self.world, self.model, self.purpose = pool, world, model, purpose

    async def publish(self, *sources: Source, at: datetime | None = None) -> None:
        """Save documents that agents may read. A changed document needs a new version number."""
        for source in sources:
            await ledger.save_source(self.pool, self.world.name, source, at or datetime.now(UTC))

    async def open(
        self, case: str, person: str, name: str, *, at: datetime | None = None, meta: dict[str, Any] | None = None
    ) -> None:
        """Open a case for a person."""
        async with self.pool.acquire() as con, con.transaction():
            await con.execute(
                "insert into subjects(world, id, name) values ($1,$2,$3) on conflict do nothing",
                self.world.name, person, name,
            )  # fmt: skip
            await con.execute(
                """insert into cases(world, id, subject_id, opened_at, meta) values ($1,$2,$3,$4,$5)
                   on conflict do nothing""",
                self.world.name, case, person, at or datetime.now(UTC), meta or {},
            )  # fmt: skip

    async def step(self, agent: str, case: str, reads: Sequence[Read], *, at: datetime | None = None) -> str:
        """Let one agent work on a case and record it. Returns the id of the step, for later steps to read.

        A step that is already recorded is not run again, so an interrupted job can simply be started again.
        """
        world, step_id, reads = self.world.name, f"{case}/{agent}", list(reads)
        if await self.pool.fetchval("select 1 from steps where world = $1 and id = $2", world, step_id):
            return step_id
        person = await self.pool.fetchval("select subject_id from cases where world = $1 and id = $2", world, case)
        if person is None:
            raise ValueError(f"case {case} is not open")
        who = self.world.agents[agent]
        slots = ledger.fill(
            reads,
            await ledger.sources_for(self.pool, world, reads),
            await ledger.passed_on_for(self.pool, world, reads),
        )
        request = who.request(slots)
        answer = await ask(self.model, who, slots, request, purpose=self.purpose)
        await ledger.record(
            self.pool, world, who, step_id=step_id, case_id=case, subject_id=person, occurred_at=at or datetime.now(UTC),
            reads=reads, slots=slots, request=request, output=answer.output,
        )  # fmt: skip
        return step_id
