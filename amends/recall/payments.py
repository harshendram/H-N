"""Paying each person once, even if a worker dies at the worst moment.

Approval and the payment order are saved in one transaction. A worker then sends each order to the bank with a
key made of the recall and the person. The bank accepts a key once, so sending it again is harmless.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import asyncpg

from amends.recall.remedy import seal

LEASE = 8.0  # seconds
Hook = Callable[[str, Any], Awaitable[None]]


class Stale(Exception):
    """The list changed after the person looked at it."""


async def approve(pool: asyncpg.Pool, recall_id: str, group: str, seen: str, *, crash: bool = False) -> int:
    async with pool.acquire() as con, con.transaction():
        rows = await con.fetch(
            """select subject_id, amount from remedies
               where recall_id = $1 and grp = $2 and state = 'draft' order by subject_id for update""",
            recall_id, group,
        )  # fmt: skip
        if seal((r["subject_id"], r["amount"]) for r in rows) != seen or not rows:
            raise Stale
        await con.execute(
            "update remedies set state = 'approved' where recall_id = $1 and grp = $2 and state = 'draft'",
            recall_id,
            group,
        )
        await con.executemany(
            "insert into outbox(key, recall_id, subject_id, amount, crash) values ($1,$2,$3,$4,$5)",
            [(f"{recall_id}/{r['subject_id']}", recall_id, r["subject_id"], r["amount"], crash) for r in rows],
        )
    return len(rows)


class Bank:
    """The bank of the demo desk, with its own table. It keeps only the first transfer for each key."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self.pool = pool

    async def transfer(self, key: str, subject_id: str, cents: int) -> bool:
        done = await self.pool.execute(
            "insert into bank_transfers(key, subject_id, amount) values ($1,$2,$3) on conflict do nothing",
            key, subject_id, cents,
        )  # fmt: skip
        return done.endswith(" 1")


async def _nothing(stage: str, order: Any) -> None:
    pass


async def deliver(pool: asyncpg.Pool, bank: Any, worker: str, *, batch: int = 20, hook: Hook = _nothing) -> int:
    """Send up to `batch` waiting orders. `hook` lets tests stop the worker between any two steps."""
    rows = await pool.fetch(
        """update outbox set worker = $1, lease_until = now() + make_interval(secs => $2), attempts = attempts + 1
           where key in (select key from outbox where state = 'pending' and (lease_until is null or lease_until < now())
                         order by key limit $3 for update skip locked)
           returning *""",
        worker, LEASE, batch,
    )  # fmt: skip
    await hook("claimed", None)

    async def send(r: Any) -> None:
        await bank.transfer(r["key"], r["subject_id"], r["amount"])
        await hook("transferred", r)
        async with pool.acquire() as con, con.transaction():
            await con.execute("update outbox set state = 'sent' where key = $1", r["key"])
            await con.execute(
                "update remedies set state = 'paid' where recall_id = $1 and subject_id = $2",
                r["recall_id"],
                r["subject_id"],
            )
        await hook("marked", r)

    await asyncio.gather(*(send(r) for r in rows))
    return len(rows)
