import asyncio
import contextlib

import pytest

from amends.recall.replay import Sampler
from amends.world import Request
from tests.conftest import SHOP, ShopModel


class SlowDisk:
    """A database that needs a moment to save, as a busy one does."""

    def __init__(self, pool):
        self.pool = pool

    def __getattr__(self, name):
        return getattr(self.pool, name)

    async def execute(self, query, *args):
        if "insert into samples" in query:
            await asyncio.sleep(0.1)
        return await self.pool.execute(query, *args)


@pytest.mark.parametrize("dies_after", [0.05, 0.25, 0.45])
async def test_a_crash_loses_no_more_answers_than_can_be_asked_at_once(pool, dies_after):
    agent = SHOP.agents["judge"]
    request = Request(agent.model, agent.effort, "judge", "pay for red\nclaim red\nfile empty", agent.schema)
    model = ShopModel()
    sampler = Sampler(SlowDisk(pool), model, purpose="test", parallel=5)
    work = asyncio.create_task(sampler.take(agent, {}, request, 40))
    await asyncio.sleep(dies_after)
    work.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await work
    lost = model.calls - await pool.fetchval("select count(*) from samples")
    assert model.calls > 0 and lost <= 5
