"""Your own agent under Amends, in one file.

    docker compose up -d --wait db
    uv run python -m examples.refunds           # a stand-in answers: no key, no cost, a few seconds
    uv run python -m examples.refunds --model   # the real model answers (about 400 short questions)

An online shop lets an agent decide refunds. Its policy said 14 days, but the shop had promised 30. Who was wrongly refused?
Run it a second time: nothing is asked again, because every answer is stored.
"""

import asyncio
import hashlib
import random
import re
import sys
from collections import Counter
from typing import Any

import asyncpg

from amends import config, db
from amends.desk import Desk
from amends.recall import remedy
from amends.recall.engine import Correction, Edit, Recall
from amends.recall.replay import Sampler
from amends.runtime.model import Answer, AzureModel, Model
from amends.world import Agent, Read, Request, Slots, Source, World, choice, quoted, schema

# 1. Say what your agent reads, and what its answer means for the customer ------------------------------------------

POLICY = Source("policy", 1, "policy", "Refund policy", "Refund an unused item if the customer asks within 14 days of delivery.")  # fmt: skip


def clerk(slots: Slots) -> tuple[str, str]:
    """Everything the agent sees comes from what it read. That is the one rule."""
    policy, order = slots["policy"][0], slots["order"][0]
    return "You decide refunds for an online shop. Apply the policy.", f"{policy.body}\n\n{quoted('order', order.body)}"


def receives(answer: dict[str, Any], slots: Slots) -> dict[str, Any]:
    """Code works out the money. The agent only says yes or no."""
    return {"cents": slots["order"][0].params["cents"] if answer["refund"] == "yes" else 0}


def shop(model: str) -> World:
    shape = schema(reason={"type": "string"}, refund=choice("yes", "no"))
    agent = Agent("clerk", model, "low", shape, clerk, lambda a, s: a["refund"], outcome=receives)
    return World(
        f"refunds-{model}", "Refund desk", {"clerk": agent}, amount=lambda o: o["cents"],
        label=lambda o: f"${o['cents'] / 100:.2f}", who=("customer", "customers"),
    )  # fmt: skip


# 2. Let it work through a Desk, which records every decision -------------------------------------------------------


async def decide(desk: Desk, orders: int) -> None:
    await desk.publish(POLICY)

    async def one(i: int) -> None:
        rng = random.Random(i)
        item, cents = rng.choice(["rain jacket", "desk lamp", "backpack", "kettle"]), rng.randrange(1500, 12000)
        days, case = rng.randint(1, 45), f"order-{i:03d}"
        text = f"One {item} for ${cents / 100:.2f}, unused. The customer asks for a refund {days} days after delivery."
        await desk.open(case, f"customer-{i:03d}", f"Customer {i}")
        await desk.publish(Source(case, 1, "order", f"Order {i}", text, {"cents": cents, "days": days}))
        await desk.step("clerk", case, [Read("policy", "source", "policy", 1), Read("order", "source", case, 1)])

    await asyncio.gather(*(one(i) for i in range(orders)))


# 3. When the policy turns out to be wrong, recall ------------------------------------------------------------------


async def recall(pool: asyncpg.Pool, world: World, model: Model) -> tuple[Recall, list[remedy.Remedy], Sampler]:
    right = Correction((Edit("policy", 1, POLICY.body.replace("14 days", "30 days")),))
    sampler = Sampler(pool, model, purpose="build")
    run = Recall(pool, world, right, sampler)
    settled = await run.run()
    return run, remedy.plan(world, run.steps, settled.values()), sampler


class StandIn:
    """Not a language model. It follows the policy, but like one it sometimes gives another answer to the same question."""

    def __init__(self, slips: float = 0.08) -> None:
        self.slips, self.asked = slips, Counter[str]()

    async def answer(self, request: Request, *, purpose: str) -> Answer:
        self.asked[request.hash] += 1
        limit, days = (int(n) for n in re.findall(r"(\d+) days", request.user))
        lucky = random.Random(hashlib.sha256(f"{self.asked[request.hash]}/{request.hash}".encode()).digest())
        yes = (days <= limit) != (lucky.random() < self.slips)
        return Answer({"reason": f"{days} days, limit {limit}", "refund": "yes" if yes else "no"}, 0, 0, 0)

    async def close(self) -> None:
        pass


async def main(real: bool) -> None:
    pool = await db.connect(size=20)
    await db.migrate(pool)
    model: Any = AzureModel(pool) if real else StandIn()
    world = shop(config.MEDIUM if real else "stand-in")
    await decide(Desk(pool, world, model), orders=60)
    run, remedies, sampler = await recall(pool, world, model)
    verdicts = [s.verdict for s in run.settled.values()]
    print(f"{len(verdicts)} decisions had read the wrong policy.")
    print(f"{verdicts.count('changed')} would have been different, {verdicts.count('unaffected')} would not, "
          f"{verdicts.count('unstable')} are unclear.")  # fmt: skip
    for r in (r for r in remedies if r.state == "draft"):
        print(f"  {r.lines[0]['case']}: owed {r.amount / 100:7.2f} dollars")
    print(f"In total ${sum(r.amount for r in remedies if r.state == 'draft') / 100:,.2f}. "
          f"Asked {sampler.count.asked} new questions, reused {sampler.count.reused} stored answers.")  # fmt: skip
    await model.close()
    await pool.close()


if __name__ == "__main__":
    asyncio.run(main("--model" in sys.argv))
