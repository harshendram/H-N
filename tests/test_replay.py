import asyncio
import contextlib

import pytest

from amends.recall.replay import Sampler
from amends.runtime.model import ModelRefused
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


@pytest.mark.parametrize("dies_after", [1, 12, 33])
async def test_a_crash_loses_no_more_answers_than_can_be_asked_at_once(pool, dies_after):
    agent = SHOP.agents["judge"]
    request = Request(agent.model, agent.effort, "judge", "pay for red\nclaim red\nfile empty", agent.schema)
    model = ShopModel()
    sampler = Sampler(SlowDisk(pool), model, purpose="test", parallel=5)
    work = asyncio.create_task(sampler.take(agent, {}, request, 40))
    while model.calls < dies_after:  # count questions, not seconds: machines differ in speed
        await asyncio.sleep(0)
    work.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await work
    lost = model.calls - await pool.fetchval("select count(*) from samples")
    assert model.calls >= dies_after and lost <= 5


async def test_a_refusal_is_stored_like_an_answer(pool):
    """Otherwise a later recall asks again, may get an answer, and reaches another result."""
    agent = SHOP.agents["judge"]
    request = Request(agent.model, agent.effort, "judge", "pay for red\nclaim red\nfile empty", agent.schema)

    class Shy(ShopModel):
        async def answer(self, request, *, purpose):
            self.calls += 1
            raise ModelRefused("not this one")

    for model in (Shy(), ShopModel()):
        with pytest.raises(ModelRefused, match="not this one"):
            await Sampler(pool, model, purpose="test").take(agent, {}, request, 2)
    assert model.calls == 0
