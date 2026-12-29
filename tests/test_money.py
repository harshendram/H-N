import asyncio
import random

import pytest

from amends.recall import payments
from amends.recall.engine import Settled
from amends.recall.payments import Bank, Stale, approve, deliver
from amends.recall.remedy import plan, seal
from tests.conftest import SHOP


def step(i, who, cents):
    from datetime import UTC, datetime

    from amends.ledger import Step

    return Step(i, i[:4], who, "judge", datetime(2026, 1, 1, tzinfo=UTC), "", {}, {}, {"cents": cents})


def changed(i, cents, via="direct", clear=True):
    return Settled(i, 1, "changed", via, outcome={"cents": cents}, evidence={"clear": clear})


def test_net_amount_counts_every_decision_once():
    steps = {"c1/j": step("c1/j", "p1", 5000), "c2/j": step("c2/j", "p1", 0)}
    (one,) = plan(SHOP, steps, [changed("c1/j", 25400), changed("c2/j", 10000, "knock_on")])
    assert (one.amount_cents, one.group, one.state) == (25400 + 10000 - 5000, "both", "draft")


def test_nothing_is_taken_back():
    (one,) = plan(SHOP, {"c1/j": step("c1/j", "p1", 9000)}, [changed("c1/j", 1000)])
    assert (one.amount_cents, one.group) == (0, "no_payment")


def test_doubt_goes_to_a_person():
    steps = {"c1/j": step("c1/j", "p1", 0), "c2/j": step("c2/j", "p2", 0)}
    out = plan(SHOP, steps, [changed("c1/j", 1000, clear=False), Settled("c2/j", 1, "unstable", "direct")])
    assert [r.state for r in out] == ["needs_person", "needs_person"]


async def orders(pool, n=25):
    await pool.execute(
        """insert into recalls(id, world, title, correction, status) values ('r1', 'shop', 't', '{}', 'review')"""
    )
    rows = [("r1", f"p{i:02d}", 100 + i, "direct", {}) for i in range(n)]
    await pool.executemany(
        "insert into remedies(recall_id, subject_id, amount_cents, grp, detail) values ($1,$2,$3,$4,$5)", rows
    )
    return seal((r[1], r[2]) for r in rows), sum(r[2] for r in rows)


async def test_approval_lapses_when_the_list_changes(pool):
    seen, _ = await orders(pool)
    await pool.execute("update remedies set amount_cents = 999999 where subject_id = 'p03'")
    with pytest.raises(Stale):
        await approve(pool, "r1", "direct", seen)
    assert await pool.fetchval("select count(*) from outbox") == 0


async def test_two_approvals_at_once_pay_once(pool):
    seen, _ = await orders(pool)
    results = await asyncio.gather(*(approve(pool, "r1", "direct", seen) for _ in range(4)), return_exceptions=True)
    assert sorted(isinstance(r, Stale) for r in results) == [False, True, True, True]


@pytest.mark.parametrize("seed", range(6))
async def test_everyone_is_paid_once_however_workers_die(pool, seed, monkeypatch):
    monkeypatch.setattr(payments, "LEASE", 0.05)
    seen, total = await orders(pool)
    await approve(pool, "r1", "direct", seen)
    rng, deaths = random.Random(seed), 0

    async def maybe_die(_):
        if rng.random() < 0.12:
            raise ConnectionError("worker died")

    for _ in range(200):
        results = await asyncio.gather(
            *(deliver(pool, Bank(pool), f"w{i}", batch=7, hook=maybe_die) for i in range(3)), return_exceptions=True
        )
        deaths += sum(isinstance(r, ConnectionError) for r in results)
        if not await pool.fetchval("select count(*) from outbox where state = 'pending'"):
            break
        await asyncio.sleep(0.03)
    paid = await pool.fetch("select subject_id, amount_cents from bank_transfers")
    assert deaths > 0
    assert (len(paid), len({r["subject_id"] for r in paid}), sum(r["amount_cents"] for r in paid)) == (25, 25, total)
    assert await pool.fetchval("select count(*) from remedies where state = 'paid'") == 25
