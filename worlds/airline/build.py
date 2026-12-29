"""Run the claims desk over every claim and record it in the ledger. Safe to stop and start again.

python -m worlds.airline.build [how many claims]
"""

import asyncio
import json
import sys
import time
from datetime import timedelta
from pathlib import Path

import asyncpg

from amends import db, ledger
from amends.runtime.ask import ask
from amends.runtime.model import AzureModel, Model
from amends.world import Read, Slots, Source
from worlds.airline import rules
from worlds.airline.desk import WORLD
from worlds.airline.rules import at

DATA = Path("data/airline")


def flight_source(f: dict) -> Source:
    status = "cancelled" if f["cancelled"] else f"arrived {f['delay_min'] // 60} h {f['delay_min'] % 60:02d} min late"
    number = f["id"].split("-")[0]
    return Source(
        f"flight/{f['id']}", 1, "flight", f"Flight record {number}, {f['day']} July 2024",
        f"Flight {number}, {f['day']} July 2024, {f['from_city']} ({f['from']}) to {f['to_city']} ({f['to']})\n"
        f"Scheduled departure: {f['departs'][:2]}:{f['departs'][2:]}\nStatus: {status}\n"
        f"Reported cause: {f['cause']}\nRemark: {f['remark']}",
    )  # fmt: skip


async def seed(pool: asyncpg.Pool, flights: list[dict], people: list[dict], claims: list[dict]) -> None:
    w = WORLD.name
    async with pool.acquire() as con, con.transaction():
        for s in (*rules.POLICY.values(), *rules.PROMPTS.values()):
            await ledger.save_source(con, w, s, at(1, month=6))
        await ledger.save_source(con, w, rules.FAULTY_PROMPT, at(rules.FAULTY_DAYS[0], 0))
        for days, s in rules.BULLETINS.values():
            await ledger.save_source(con, w, s, at(days[0], 6))
        for f in flights:
            await ledger.save_source(con, w, flight_source(f), at(f["day"], 23))
        await con.executemany(
            "insert into subjects(world, id, name) values ($1,$2,$3) on conflict do nothing",
            [(w, p["id"], p["name"]) for p in people],
        )
        for c in claims:
            message = Source(f"message/{c['id']}", 1, "message", f"Message for claim {c['id']}", c["message"])
            await ledger.save_source(con, w, message, at(c["day"], 23))
            await con.execute(
                "insert into cases(world, id, subject_id, opened_at, meta) values ($1,$2,$3,$4,$5) on conflict do nothing",
                w, c["id"], c["person"], at(c["decided_day"], 9), {"flight": c["flight"], "day": c["day"], "decided_day": c["decided_day"]},
            )  # fmt: skip


def prompt_version(agent: str, decided_day: int) -> int:
    return 2 if agent == "adjudicator" and decided_day in rules.FAULTY_DAYS else 1


async def handle(pool: asyncpg.Pool, model: Model, claim: dict, history: list[str]) -> str:
    """One claim through all four agents. Returns the id of the note written for the next one."""
    case, when = claim["id"], at(claim["decided_day"], 9) + timedelta(seconds=int(claim["id"][1:]) * 60)
    prompt = lambda a: Read("prompt", "source", f"prompt/{a}", prompt_version(a, claim["decided_day"]))  # noqa: E731
    flight = Read("flight", "source", f"flight/{claim['flight']}", 1)
    bulletins = [Read("bulletins", "source", k, 1) for k, (days, _) in rules.BULLETINS.items() if claim["day"] in days]
    plan: list[tuple[str, list[Read]]] = [
        ("reader", [prompt("reader"), Read("message", "source", f"message/{case}", 1)]),
        ("cause", [prompt("cause"), Read("policy", "source", "policy/cause", 1), *bulletins, flight]),
        (
            "adjudicator",
            [
                prompt("adjudicator"),
                *(Read("policy", "source", f"policy/{p}", 1) for p in ("expenses", "evidence", "goodwill")),
                flight,
                Read("facts", "step", f"{case}/reader"),
                Read("cause", "step", f"{case}/cause"),
                *(Read("history", "step", h) for h in history),
            ],
        ),
        (
            "memory",
            [
                prompt("memory"),
                flight,
                Read("cause", "step", f"{case}/cause"),
                Read("decision", "step", f"{case}/adjudicator"),
            ],
        ),
    ]
    for i, (name, reads) in enumerate(plan):
        step_id = f"{case}/{name}"
        if await pool.fetchval("select 1 from steps where world = $1 and id = $2", WORLD.name, step_id):
            continue
        agent = WORLD.agents[name]
        slots: Slots = ledger.fill(
            reads,
            await ledger.sources_for(pool, WORLD.name, reads),
            await ledger.passed_on_for(pool, WORLD.name, reads),
        )
        request = agent.request(slots)
        answer = await ask(model, agent, slots, request, purpose="build")
        await ledger.record(
            pool, WORLD.name, agent, step_id=step_id, case_id=case, subject_id=claim["person"],
            occurred_at=when + timedelta(seconds=i * 10), reads=reads, slots=slots, request=request, output=answer.output,
        )  # fmt: skip
    return f"{case}/memory"


async def main(limit: int | None) -> None:
    flights = json.loads((DATA / "flights.json").read_text(encoding="utf-8"))
    book = json.loads((DATA / "claims.json").read_text(encoding="utf-8"))
    pool = await db.connect(size=30)
    await db.migrate(pool)
    await seed(pool, flights, book["people"], book["claims"])
    model = AzureModel(pool)
    by_person: dict[str, list[dict]] = {}
    for c in book["claims"]:
        by_person.setdefault(c["person"], []).append(c)
    groups = sorted(by_person.values(), key=lambda g: -len(g))
    if limit:
        groups = groups[:limit]
    gate, done, began = asyncio.Semaphore(24), 0, time.monotonic()

    async def person(claims: list[dict]) -> None:
        nonlocal done
        async with gate:
            notes: list[str] = []
            for c in sorted(claims, key=lambda c: (c["decided_day"], c["id"])):
                notes.append(await handle(pool, model, c, list(notes)))
                done += 1
                if done % 25 == 0:
                    print(f"{done} claims, {time.monotonic() - began:.0f}s", flush=True)

    results = await asyncio.gather(*(person(g) for g in groups), return_exceptions=True)
    for e in [r for r in results if isinstance(r, Exception)][:5]:
        print("failed:", type(e).__name__, str(e)[:200])
    print("steps", await pool.fetchval("select count(*) from steps where world = $1", WORLD.name))
    print("spend", [dict(r) for r in await pool.fetch("select purpose, calls, usd::float from spend")])
    await model.close()
    await pool.close()


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else None))
