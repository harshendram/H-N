import asyncio

from amends.runtime import limiter


async def test_visitors_go_before_background_work(pool):
    await pool.execute("insert into limiter(model, tokens, per_minute) values ('m', 0, 1200)")  # 20 a second
    order: list[str] = []

    async def ask(who: str) -> None:
        await limiter.take(pool, "m", visitor=who == "visitor")
        order.append(who)

    background = [asyncio.create_task(ask("background")) for _ in range(40)]
    while len(order) < 5:  # the queue is full and moving
        await asyncio.sleep(0.01)
    before = len(order)
    await asyncio.gather(*(ask("visitor") for _ in range(10)))
    passed = order[before:].count("background")
    await asyncio.gather(*background)
    assert order.count("background") == 40  # nobody starves for good
    assert passed <= 6, order  # with equal chances, about 25 would have come first
