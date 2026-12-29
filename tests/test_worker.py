import asyncio
import contextlib

from amends import config, worker
from amends.runtime.model import ModelDown
from tests.conftest import FIXED, SHOP, ShopModel, fill_shop


class Slow(ShopModel):
    async def answer(self, request, *, purpose):
        await asyncio.sleep(0.02)
        return await super().answer(request, purpose=purpose)


async def _wait(pool, status, seconds=25):
    for _ in range(int(seconds / 0.1)):
        if await pool.fetchval("select status from recalls where id = 'r'") == status:
            return
        await asyncio.sleep(0.1)
    raise AssertionError(await pool.fetchrow("select status, error, attempts from recalls"))


async def test_a_killed_worker_is_replaced_and_no_stored_answer_is_bought_twice(pool, monkeypatch):
    monkeypatch.setitem(worker.WORLDS, "shop", SHOP)
    monkeypatch.setattr(worker, "LEASE", 2.0)
    monkeypatch.setattr(worker, "_keep", _fast_keep)
    await fill_shop(pool, ShopModel())
    await pool.execute(
        "insert into recalls(id, world, title, correction) values ('r', 'shop', 't', $1)",
        {"edits": [{"source_id": "rule", "version": 1, "body": FIXED, "params": {}}]},
    )
    model = Slow()
    slots = [asyncio.create_task(worker.slot(pool, model, f"w{i}")) for i in range(2)]
    await _wait(pool, "running")
    while not await pool.fetchval("select count(*) from samples"):
        await asyncio.sleep(0.01)
    await pool.execute("update recalls set killed = true where id = 'r'")
    await _wait(pool, "review")
    for s in slots:
        s.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await s
    row = await pool.fetchrow("select attempts, stats from recalls")
    kinds = [r["kind"] for r in await pool.fetch("select kind from recall_events order by seq")]
    assert row["attempts"] == 2 and "worker_died" in kinds
    assert row["stats"]["verdicts"]["changed"] == 20 and row["stats"]["knock_on"] == 10
    assert row["stats"]["owed"] == 10 * (1000 - 5000 + 5000)
    # Every stored answer was bought once, apart from calls that were in the air when the worker died.
    assert model.calls <= await pool.fetchval("select count(*) from samples") + 48


async def _fast_keep(pool, recall_id, name, asked):
    while True:
        await asyncio.sleep(0.05)
        row = await pool.fetchrow(
            """update recalls set lease_until = case when killed then lease_until else now() + interval '2 seconds' end
               where id = $1 and worker = $2 returning killed""",
            recall_id, name,
        )  # fmt: skip
        if row is None or row["killed"]:
            raise worker.Killed


async def test_finished_results_are_shown_while_others_still_wait(pool, monkeypatch):
    """One slow answer must not hold back the results that are already there."""
    monkeypatch.setitem(worker.WORLDS, "shop", SHOP)
    await fill_shop(pool, ShopModel())
    await pool.execute(
        "insert into recalls(id, world, title, correction) values ('r', 'shop', 't', $1)",
        {"edits": [{"source_id": "rule", "version": 1, "body": FIXED, "params": {}}]},
    )
    may_go_on = asyncio.Event()

    class Stuck(ShopModel):
        async def answer(self, request, *, purpose):
            if request.system == "note":  # the second wave
                await may_go_on.wait()
            return await super().answer(request, purpose=purpose)

    slot = asyncio.create_task(worker.slot(pool, Stuck(), "w"))
    try:
        for _ in range(100):
            shown = await pool.fetchval("select count(*) from recall_steps where wave = 1")
            if shown == 30:
                break
            await asyncio.sleep(0.1)
        assert shown == 30, "results were finished but not saved"
        may_go_on.set()
        await _wait(pool, "review")
        assert await pool.fetchval("select count(*) from recall_steps") == (
            await pool.fetchval("select (stats->>'reached_steps')::int from recalls")
        )
    finally:
        slot.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await slot


async def test_a_failed_audit_does_not_undo_a_finished_recall(pool, monkeypatch):
    monkeypatch.setitem(worker.WORLDS, "shop", SHOP)
    monkeypatch.setattr(worker, "AUDIT_PAUSES", (0, 0))
    await fill_shop(pool, ShopModel())
    await pool.execute(
        "insert into recalls(id, world, purpose, title, correction) values ('r', 'shop', 'showcase', 't', $1)",
        {"edits": [{"source_id": "rule", "version": 1, "body": FIXED, "params": {}}]},
    )
    tries = []

    class NoOpponent(ShopModel):
        async def answer(self, request, *, purpose):
            if request.model == config.LARGE:
                tries.append(1)
                raise ModelDown("503")
            return await super().answer(request, purpose=purpose)

    row = await worker.claim(pool, "w")
    await worker.handle(pool, NoOpponent(), row, "w")
    after = await pool.fetchrow("select status, error, stats from recalls")
    assert (after["status"], after["error"], len(tries)) == ("review", None, 2)
    assert after["stats"]["knock_on"] == 10 and "audit" not in after["stats"]
