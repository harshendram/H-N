"""Collecting repeated answers to one exact request, without paying twice for one that is stored."""

import asyncio
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

import asyncpg

from amends import ledger
from amends.runtime.ask import ask
from amends.runtime.model import Answer, Model, ModelRefused
from amends.world import Agent, Request, Slots

REFUSED = "refused by the model"  # stored in place of an answer. No agent has an output field with this name


@dataclass
class Count:
    reused: int = 0
    asked: int = 0


class Sampler:
    def __init__(
        self, pool: asyncpg.Pool, model: Model, *, purpose: str, answers: str = "live", parallel: int = 48
    ) -> None:
        self.pool, self.model, self.purpose, self.answers = pool, model, purpose, answers
        self.gate = asyncio.Semaphore(parallel)
        self.locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self.known: dict[str, dict[int, dict[str, Any]]] = {}
        self.count = Count()

    async def take(self, agent: Agent, slots: Slots, request: Request, n: int) -> list[dict[str, Any]]:
        """The first n answers to this request. Missing ones are asked for and stored at once."""
        key = request.hash
        async with self.locks[key]:  # the same request in two places waits instead of asking twice
            if key not in self.known:
                rows = await self.pool.fetch(
                    "select idx, output from samples where request_hash = $1 and pool = $2", key, self.answers
                )
                self.known[key] = {r["idx"]: r["output"] for r in rows}
                self.count.reused += len(rows)
                if not rows:
                    await ledger.save_request(self.pool, request)
            have = self.known[key]
            await asyncio.gather(*(self._ask(agent, slots, request, key, i) for i in range(n) if i not in have))
            first = [have[i] for i in range(n)]
            for output in first:
                if REFUSED in output:
                    raise ModelRefused(output[REFUSED])
            return first

    async def _ask(self, agent: Agent, slots: Slots, request: Request, key: str, idx: int) -> None:
        # The place in the queue is kept until the answer is saved. A crash can then lose at most `parallel` answers,
        # even when the database is slow.
        async with self.gate:
            try:
                answer = await ask(self.model, agent, slots, request, purpose=self.purpose)
            except ModelRefused as error:  # an answer too: without it, a later recall would ask again and could differ
                answer = Answer({REFUSED: str(error)}, 0, 0, 0)
            # If another worker stored this one first, its answer wins, so that every worker sees the same thing.
            await self.pool.execute(
                """insert into samples(request_hash, pool, idx, output, tokens_in, tokens_out, latency_ms)
                   values ($1,$2,$3,$4,$5,$6,$7) on conflict do nothing""",
                key, self.answers, idx, answer.output, answer.tokens_in, answer.tokens_out, answer.latency_ms,
            )  # fmt: skip
            self.known[key][idx] = await self.pool.fetchval(
                "select output from samples where request_hash = $1 and pool = $2 and idx = $3", key, self.answers, idx
            )
        self.count.asked += 1
