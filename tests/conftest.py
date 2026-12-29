"""A small invented world where the right answer is known, and a database for it."""

import asyncio
import hashlib
import os
import random
from datetime import UTC, datetime, timedelta

import asyncpg
import pytest

from amends import db, ledger
from amends.runtime.model import Answer
from amends.world import Agent, Read, Request, Source, World, choice, schema

TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql://amends:amends@localhost:15432/amends_test")


@pytest.fixture
async def pool():
    base, name = TEST_DB.rsplit("/", 1)
    name = f"{name}_{os.environ.get('PYTEST_XDIST_WORKER', 'main')}"
    admin = await asyncpg.connect(f"{base}/postgres")
    if not await admin.fetchval("select 1 from pg_database where datname = $1", name):
        await admin.execute(f'create database "{name}"')
    await admin.execute(f'alter database "{name}" set synchronous_commit = off')  # faster; tests need no durability
    await admin.close()
    pool = await db.connect(f"{base}/{name}", size=8)
    async with pool.acquire() as con:
        await con.execute("drop schema public cascade; create schema public")
    await db.migrate(pool)
    yield pool
    await pool.close()


def _judge(slots):
    notes = " ".join(n["note"] for n in slots.get("history", []))
    return "judge", f"RULE {slots['rule'][0].body}\nCLAIM {slots['claim'][0].body}\nFILE {notes or 'empty'}"


def _note(slots):
    return "note", f"DECIDED {slots['decision'][0]['pay']} CREDIT {slots['decision'][0]['credit']}"


SHOP = World(
    name="shop",
    title="Test shop",
    agents={
        "judge": Agent(
            "judge", "gpt-5.4-mini", "low", schema(pay=choice("yes", "no"), credit=choice(0, 50)), _judge,
            lambda o, s: o, outcome=lambda o, s: {"cents": (1000 if o["pay"] == "yes" else 0) + o["credit"] * 100},
        ),
        "note": Agent("note", "gpt-5.4-mini", "none", schema(note={"type": "string"}), _note, lambda o, s: o, tested=False),
    },
    cents=lambda o: o["cents"],
    label=lambda o: f"${o['cents'] / 100:.0f}",
)  # fmt: skip


class ShopModel:
    """Follows the shop's rule, except for a share of answers that are wrong at random."""

    def __init__(self, noise: float = 0.0, seed: int = 1, crash_after: int | None = None) -> None:
        self.noise, self.seed, self.crash_after = noise, seed, crash_after
        self.calls = 0
        self.per_request: dict[str, int] = {}

    async def answer(self, request: Request, *, purpose: str) -> Answer:
        self.calls += 1
        if self.crash_after is not None and self.calls > self.crash_after:
            raise asyncio.CancelledError("the worker was killed")
        n = self.per_request[request.hash] = self.per_request.get(request.hash, 0) + 1
        key = f"{self.seed}/{request.hash}/{n}".encode()
        rng = random.Random(hashlib.sha256(key).digest())
        await asyncio.sleep(0)
        if request.system == "note":
            words = request.user.split()
            text = f"{rng.choice(['Paid', 'Decision', 'Result'])}: {words[1]}. " + (
                "A credit was given." if words[3] != "0" else "No credit."
            )
            return Answer({"note": text}, 10, 10, 1)
        rule, claim, file = request.user.split("\n")
        wrong_to_refuse = "blue" in rule
        pay = "yes" if ("red" in claim or (wrong_to_refuse and "blue" in claim)) else "no"
        credit = 50 if pay == "no" and "A credit was given" not in file else 0
        if rng.random() < self.noise:
            pay = "no" if pay == "yes" else "yes"
        return Answer({"pay": pay, "credit": credit}, 10, 10, 1)


RULE = "pay for red"
FIXED = "pay for red and blue"


async def fill_shop(pool, model, people: int = 30) -> None:
    """Person i has two claims. Rule 1 applied to the first claim, rule 2 (never wrong) to the second."""
    start = datetime(2026, 1, 1, tzinfo=UTC)
    async with pool.acquire() as con:
        await ledger.save_source(con, "shop", Source("rule", 1, "policy", "Rule", RULE), start)
        await ledger.save_source(con, "shop", Source("other-rule", 1, "policy", "Rule", RULE), start)
        for i in range(people):
            await con.execute("insert into subjects(world, id, name) values ('shop', $1, $1)", f"p{i:02d}")
            for part, color in (("a", ["red", "blue", "green"][i % 3]), ("b", "green")):
                case = f"p{i:02d}{part}"
                await ledger.save_source(
                    con, "shop", Source(f"claim/{case}", 1, "claim", "Claim", f"{color} item {case}"), start
                )
                await con.execute(
                    "insert into cases(world, id, subject_id, opened_at) values ('shop', $1, $2, $3)",
                    case,
                    f"p{i:02d}",
                    start,
                )

    async def person(i: int) -> None:
        notes: list[Read] = []
        for part, rule in (("a", "rule"), ("b", "other-rule")):
            case = f"p{i:02d}{part}"
            plan = [
                ("judge", [Read("rule", "source", rule, 1), Read("claim", "source", f"claim/{case}", 1), *notes]),
                ("note", [Read("decision", "step", f"{case}/judge")]),
            ]
            for j, (name, reads) in enumerate(plan):
                agent = SHOP.agents[name]
                slots = ledger.fill(
                    reads,
                    await ledger.sources_for(pool, "shop", reads),
                    await ledger.passed_on_for(pool, "shop", reads),
                )
                request = agent.request(slots)
                answer = await model.answer(request, purpose="build")
                await ledger.record(
                    pool, "shop", agent, step_id=f"{case}/{name}", case_id=case, subject_id=f"p{i:02d}",
                    occurred_at=start + timedelta(minutes=i, seconds=j + (30 if part == "b" else 0)),
                    reads=reads, slots=slots, request=request, output=answer.output,
                )  # fmt: skip
            notes = [Read("history", "step", f"{case}/note")]

    await asyncio.gather(*(person(i) for i in range(people)))
