"""The background worker: runs recalls and sends payments.

    python -m amends.worker

A recall belongs to one worker for as long as the worker keeps renewing its lease. If the worker dies, the lease
runs out and another one starts the recall again. Stored answers make the second run quick and free.
"""

import asyncio
import contextlib
import os
import time
import uuid
from collections import Counter
from collections.abc import Callable
from typing import Any

import asyncpg

from amends import crew, db
from amends.canonical import stable
from amends.recall import audit, remedy
from amends.recall.engine import Correction, Recall, Settled
from amends.recall.payments import Bank, deliver
from amends.recall.replay import Sampler
from amends.recall.verdict import DEFAULT
from amends.runtime.adaption import reviewer
from amends.runtime.budget import BudgetSpent
from amends.runtime.model import AzureModel, Model, ModelDown, ModelRefused, NoKey
from worlds.registry import WORLDS

LEASE = 12.0
SLOTS = 4  # recalls at the same time
CREWS = 4  # crews at the same time. They mostly wait for a model
AUDIT_PAUSES = (20, 60, 0)  # seconds to wait after each failed try


class Killed(Exception):
    """A visitor pressed the button. The worker stops at once and cleans up nothing."""


async def event(con: Any, recall_id: str, kind: str, data: dict[str, Any]) -> None:
    await con.execute("insert into recall_events(recall_id, kind, data) values ($1,$2,$3)", recall_id, kind, data)


async def claim(pool: asyncpg.Pool, worker: str) -> asyncpg.Record | None:
    async with pool.acquire() as con, con.transaction():
        row = await con.fetchrow(
            """update recalls set status = 'running', worker = $1, attempts = attempts + 1, killed = false,
                                  lease_until = now() + make_interval(secs => $2)
               where id = (select id from recalls
                           where status = 'queued' or (status = 'running' and lease_until < now())
                           order by (purpose <> 'visitor'), created_at limit 1 for update skip locked)
               returning *""",
            worker, LEASE,
        )  # fmt: skip
        if row:
            # A second attempt rebuilds the results from the start, so the screen starts again too.
            await con.execute("delete from recall_steps where recall_id = $1", row["id"])
            await event(con, row["id"], "started", {"worker": worker, "attempt": row["attempts"]})
        return row


async def _keep(pool: asyncpg.Pool, recall_id: str, worker: str, asked: Callable[[], int] = lambda: 0) -> None:
    """Renew the lease until told to stop. Raises if the recall was taken over or the worker was killed."""
    while True:
        await asyncio.sleep(1.5)
        row = await pool.fetchrow(
            """update recalls set asked = $4, lease_until = case when killed then lease_until
                                                                else now() + make_interval(secs => $3) end
               where id = $1 and worker = $2 returning killed""",
            recall_id, worker, LEASE, asked(),
        )  # fmt: skip
        if row is None or row["killed"]:
            raise Killed


async def run(pool: asyncpg.Pool, row: asyncpg.Record, worker: str, model: Model, sampler: Sampler) -> None:
    recall_id, world = row["id"], WORLDS[row["world"]]
    began = time.monotonic()
    correction = Correction.of(row["correction"])
    waiting: list[Settled] = []
    saving = asyncio.Lock()

    async def report(done: list[Settled]) -> None:
        if row["crash"] and row["attempts"] == 1 and any(s.wave >= 2 for s in done):
            await flush()
            raise Killed
        waiting.extend(done)

    async def flush() -> None:
        async with saving:
            done, waiting[:] = list(waiting), []
            if not done:
                return
            try:
                await save(done)
            except BaseException:
                waiting[:0] = done  # not saved, so keep them for the next try
                raise

    async def save(done: list[Settled]) -> None:
        async with pool.acquire() as con, con.transaction():
            await con.executemany(
                """insert into recall_steps(recall_id, world, step_id, wave, verdict, via, passed_on, outcome, evidence)
                   values ($1,$2,$3,$4,$5,$6,$7,$8,$9) on conflict do nothing""",
                [
                    (recall_id, world.name, s.step_id, s.wave, s.verdict, s.via, s.passed_on, s.outcome, s.evidence)
                    for s in done
                ],
            )
            data = {
                "wave": max(s.wave for s in done), "settled": [[s.step_id, s.verdict, s.via] for s in done],
                "asked": sampler.count.asked, "reused": sampler.count.reused,
            }  # fmt: skip
            await event(con, recall_id, "settled", data)

    async def flush_often() -> None:
        """Twice a second, whether or not new results come in. A slow answer must not hold back finished ones."""
        while True:
            await asyncio.sleep(0.5)
            with contextlib.suppress(asyncpg.PostgresError, asyncpg.InterfaceError, OSError):
                await flush()

    recall = Recall(pool, world, correction, sampler, subjects=row["subjects"], report=report)
    often = asyncio.create_task(flush_often())
    try:
        settled = await recall.run()
        await flush()  # also waits for a save that is still going on
    finally:
        often.cancel()
    decisions = {i: s for i, s in settled.items() if recall.steps[i].outcome is not None}
    remedies = remedy.plan(world, recall.steps, settled.values())
    calls = sampler.count
    stats = {
        "reached_steps": len(settled),
        "reached_decisions": len(decisions),
        "reached_people": len({recall.steps[i].subject_id for i in settled}),
        "verdicts": dict(Counter(s.verdict for s in decisions.values())),
        "knock_on": sum(s.verdict == "changed" and s.via == "knock_on" for s in decisions.values()),
        "people_owed": sum(r.state == "draft" for r in remedies),
        "owed": sum(r.amount for r in remedies if r.state == "draft"),
        "needs_person": sum(r.state == "needs_person" for r in remedies),
        "asked": calls.asked,
        "reused": calls.reused,
        "seconds": round(time.monotonic() - began, 1),
        "fdr": DEFAULT.fdr,
        "waves": max((s.wave for s in settled.values()), default=0),
    }
    async with pool.acquire() as con, con.transaction():
        owner = await con.fetchval(
            """update recalls set status = 'review', stats = $3, finished_at = now(), lease_until = null
               where id = $1 and worker = $2 and status = 'running' returning id""",
            recall_id, worker, stats,
        )  # fmt: skip
        if owner is None:  # another worker took over; its result is the same, so ours is not needed
            return
        await con.executemany(
            """insert into remedies(recall_id, subject_id, amount, grp, detail, state)
               values ($1,$2,$3,$4,$5,$6) on conflict do nothing""",
            [(recall_id, r.subject_id, r.amount, r.group, {"lines": r.lines}, r.state) for r in remedies],
        )
        await event(con, recall_id, "finished", stats)
    if row["purpose"] == "showcase":
        for wait in AUDIT_PAUSES:
            try:
                return await check_untouched(pool, model, sampler, row, recall)
            except (ModelDown, ModelRefused, BudgetSpent) as error:  # the recall itself is finished and stays so
                print(
                    stable({"recall": recall_id, "audit": type(error).__name__, "text": str(error)[:300]}), flush=True
                )
                await asyncio.sleep(wait)


async def check_untouched(pool: asyncpg.Pool, model: Model, sampler: Sampler, row: Any, recall: Recall) -> None:
    """After a full recall: is the record complete, and did we miss anybody? The answers are added to its statistics."""
    parts = (pool, recall.world, recall.correction, sampler, recall.settled)
    rebuilt = await audit.rebuild(pool, recall.world)
    found, argued = await asyncio.gather(
        audit.random_check(*parts, size=30, seed=row["id"]),
        audit.challenge(pool, model, *parts[1:], title=row["title"], seed=row["id"]),
    )
    found |= {"rebuilt": {"steps": rebuilt.steps, "exact": rebuilt.exact}, "challenger": argued}
    await pool.execute("update recalls set stats = stats || $2 where id = $1", row["id"], {"audit": found})


async def handle(pool: asyncpg.Pool, model: Model, row: asyncpg.Record, worker: str) -> None:
    sampler = Sampler(pool, model, purpose=row["purpose"])
    work = asyncio.create_task(run(pool, row, worker, model, sampler))
    keep = asyncio.create_task(_keep(pool, row["id"], worker, lambda: sampler.count.asked))
    done, _ = await asyncio.wait({work, keep}, return_when=asyncio.FIRST_COMPLETED)
    for task in {work, keep} - done:
        task.cancel()
        await asyncio.wait({task})  # not `await task`: that would also swallow a stop signal for this slot
    error = next(iter(done)).exception()
    if error is None:
        return
    if isinstance(error, Killed):
        await event(pool, row["id"], "worker_died", {"worker": worker})
        return  # no clean-up on purpose: the lease has to run out, as after a real crash
    # Budget and provider problems are told to the visitor; anything else is retried twice.
    known = {"BudgetSpent": "budget", "ModelDown": "provider", "NoKey": "no_key"}.get(type(error).__name__)
    if known or row["attempts"] >= 3:
        await pool.execute(
            "update recalls set status = 'failed', error = $2, lease_until = null where id = $1 and status = 'running'",
            row["id"],
            known or "internal",
        )
        await event(pool, row["id"], "failed", {"why": known or "internal"})
    else:
        await pool.execute("update recalls set lease_until = now() where id = $1", row["id"])
    if not isinstance(error, BudgetSpent | NoKey):
        print(stable({"recall": row["id"], "error": type(error).__name__, "text": str(error)[:300]}), flush=True)


async def slot(pool: asyncpg.Pool, model: Model, name: str) -> None:
    while True:
        try:
            row = await claim(pool, name)
            if row is None:
                await asyncio.sleep(0.4)
                continue
            await handle(pool, model, row, name)
        except (asyncpg.PostgresError, asyncpg.InterfaceError, OSError) as error:
            print(stable({"slot": name, "error": type(error).__name__}), flush=True)
            await asyncio.sleep(2)


async def _die_if_asked(stage: str, order: Any) -> None:
    """The worst moment to die: the bank has paid, and we have not noted it down."""
    if stage == "transferred" and order["crash"] and order["attempts"] == 1:
        raise Killed


async def pay(pool: asyncpg.Pool, name: str) -> None:
    bank = Bank(pool)
    while True:
        try:
            if not await deliver(pool, bank, name, hook=_die_if_asked):
                await asyncio.sleep(0.7)
        except Killed:
            continue  # nothing was cleaned up; the orders wait until their lease runs out
        except (asyncpg.PostgresError, asyncpg.InterfaceError, OSError) as error:
            print(stable({"slot": name, "error": type(error).__name__}), flush=True)
            await asyncio.sleep(2)


async def beat(pool: asyncpg.Pool, name: str) -> None:
    """A sign of life for the architecture view. Nothing depends on it: a lease alone decides who owns a recall."""
    while True:
        with contextlib.suppress(asyncpg.PostgresError, asyncpg.InterfaceError, OSError):
            await pool.execute(
                """insert into kv(key, value) values ('worker/' || $1, $2)
                   on conflict (key) do update set at = now()""",
                name, {"slots": SLOTS},
            )  # fmt: skip
            await pool.execute("delete from kv where key like 'worker/%' and at < now() - interval '1 hour'")
        await asyncio.sleep(5)


async def main() -> None:
    pool = await db.connect(size=int(os.environ.get("DB_POOL", "24")))
    await db.migrate(pool)
    model = AzureModel(pool)
    checks = reviewer(pool, model)
    host = uuid.uuid4().hex[:4]
    print(stable({"worker": host, "slots": SLOTS}), flush=True)
    await asyncio.gather(
        *(slot(pool, model, f"{host}-{i}") for i in range(SLOTS)),
        *(crew.slot(pool, model, f"{host}-crew{i}", checks) for i in range(CREWS)),
        pay(pool, f"{host}-pay"),
        beat(pool, host),
    )


if __name__ == "__main__":
    asyncio.run(main())
