from amends.recall import audit
from amends.recall.engine import Settled
from amends.recall.replay import Sampler
from tests.conftest import SHOP, ShopModel, fill_shop
from tests.test_engine import FIX, recall


async def test_an_exact_ledger_and_a_damaged_one(pool):
    await fill_shop(pool, ShopModel())
    whole = await audit.rebuild(pool, SHOP)
    assert (whole.steps, whole.exact) == (120, 120)
    # Losing one link means that the recorded request can no longer be rebuilt, so the gap cannot hide.
    await pool.execute("delete from reads where step_id = 'p01b/judge' and kind = 'step'")
    assert (await audit.rebuild(pool, SHOP)).exact == 119


async def test_the_audit_finds_a_planted_miss(pool):
    await fill_shop(pool, ShopModel())
    settled, sampler = await recall(pool, ShopModel())
    clean = await audit.random_check(pool, SHOP, FIX, sampler, settled, size=100, seed="x")
    assert clean["missed"] == [] and clean["checked"] == clean["pile"] > 0
    settled["p01a/judge"] = Settled(
        "p01a/judge", 1, "unaffected", "direct"
    )  # pretend that the recall overlooked this one
    found = await audit.random_check(
        pool, SHOP, FIX, Sampler(pool, ShopModel(), purpose="test"), settled, size=100, seed="x"
    )
    assert [m["step"] for m in found["missed"]] == ["p01a/judge"]
