from amends.desk import Desk
from examples import refunds


async def test_the_example_finds_exactly_the_wrongly_refused(pool):
    world, model = refunds.shop("stand-in"), refunds.StandIn(slips=0)
    await refunds.decide(Desk(pool, world, model), orders=40)
    run, remedies, _ = await refunds.recall(pool, world, model)
    orders = await pool.fetch("select id, params from sources where kind = 'order'")
    wronged = {o["id"]: o["params"]["cents"] for o in orders if 14 < o["params"]["days"] <= 30}
    assert wronged and {r.lines[0]["case"]: r.amount for r in remedies} == wronged
    assert len(run.settled) == 40

    asked = model.asked.total()
    again, same, sampler = await refunds.recall(pool, world, model)
    assert model.asked.total() == asked and sampler.count.asked == 0 and same == remedies


async def test_a_stand_in_that_slips_does_not_cost_anybody_money(pool):
    world, model = refunds.shop("stand-in"), refunds.StandIn(slips=0.08)
    await refunds.decide(Desk(pool, world, model), orders=60)
    _, remedies, _ = await refunds.recall(pool, world, model)
    days = {
        o["id"]: o["params"]["days"] for o in await pool.fetch("select id, params from sources where kind = 'order'")
    }
    paid = [r for r in remedies if r.state == "draft"]
    assert paid and all(14 < days[r.lines[0]["case"]] <= 30 for r in paid)
