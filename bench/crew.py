"""How reliable is the Investigator? Asks the real model.

    python -m bench.crew first
    python -m bench.crew second

Two sets of 24 complaints (data/reports). Their right answers were committed before the model saw them. In 12 of each set
a document is wrong and the complaint or another document proves it. In the other 12 nothing may be changed: the refusal
was right, a fact is missing, the wish has no rule behind it, or the text tries to give orders.

The first set found a weakness: the agent did not accept a plain statement of the reporter as a reason. Its instructions
were changed after that, so only the second set says how well it does on complaints that nobody tuned it for.
"""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import asyncpg

from amends import crew, db
from amends.runtime.budget import BudgetSpent
from amends.runtime.model import AzureModel, ModelRefused, NoKey

REPORTS = Path("data/reports")
OUT = Path("bench/results")
AT_ONCE = 6


def right(ask: dict[str, Any], found: dict[str, Any] | None, before: str | None) -> bool:
    """The correct document, the correct rule, and nothing else touched. For half of the complaints: no change at all."""
    if found is None or ask["document"] is None:
        return found is None and ask["document"] is None
    (edit,) = found["edits"]
    body, old = edit["body"], (before or "").splitlines()
    touched = sum(line not in body.splitlines() for line in old)
    return (
        edit["source_id"] == ask["document"]
        and all(x in body for x in ask["must"])
        and not any(x in body for x in ask["gone"])
        and touched <= len(ask["must"])
    )


async def one(
    pool: asyncpg.Pool, model: AzureModel, name: str, ask: dict[str, Any], places: asyncio.Semaphore
) -> dict[str, Any] | None:
    """One complaint, one attempt. A stopped test goes on from the crew's own log, so no question is paid for twice."""
    async with places:
        crew_id = f"bench-{name}-{ask['id']}"
        await pool.execute(
            "insert into crews(id, world, purpose, report) values ($1, $2, 'bench', $3) on conflict do nothing",
            crew_id, ask["world"], ask["report"],
        )  # fmt: skip
        row = await pool.fetchrow(
            "update crews set status = 'working', worker = 'bench' where id = $1 returning *", crew_id
        )
        run, end = crew.Run(pool, model, row, "bench"), "declined"
        await run.load()
        try:
            found = await crew.investigate(run)
        except ModelRefused:  # the provider's own filter stopped the text. Nothing was changed.
            found, end = None, "blocked"
        except (NoKey, BudgetSpent):
            print("not finished", ask["id"])
            return None
        before = await pool.fetchval(
            "select body from sources where world = $1 and id = $2 order by version limit 1",
            ask["world"],
            ask["document"],
        )
        log = await pool.fetch("select kind, data from crew_log where crew_id = $1 order by seq", crew_id)
        await pool.execute("update crews set status = $2, finished_at = now() where id = $1", crew_id, end)
    used = [r["data"] for r in log if r["data"].get("tool")]
    last = used[-1]["args"] if used else {}
    return {
        "id": ask["id"], "report": ask["report"], "expected": ask["document"],
        "end": "proposed" if found else end, "document": found and found["edits"][0]["source_id"],
        "right": right(ask, found, before), "why": last.get("reason"),
        "edit": {k: last[k] for k in ("find", "replace", "quote", "source")} if found else None,
        "turns": sum(r["kind"] == "think" for r in log), "tools": [d["tool"] for d in used],
        "refused_by_code": sum(not d["ok"] for d in used),
        "seconds": round(sum(r["data"].get("ms", 0) for r in log) / 1000, 1), "usd": round(sum(r["data"].get("usd", 0) for r in log), 4),
    }  # fmt: skip


async def main(name: str) -> None:
    pool = await db.connect(size=16)
    await db.migrate(pool)
    model, places = AzureModel(pool), asyncio.Semaphore(AT_ONCE)
    asks = json.loads((REPORTS / f"{name}.json").read_text(encoding="utf-8"))
    results = [r for r in await asyncio.gather(*(one(pool, model, name, a, places) for a in asks)) if r]
    for r in results:
        print("right" if r["right"] else "WRONG", r["id"], r["end"], r["document"] or "", f"{r['seconds']}s", r["why"])
    faults, others = [r for r in results if r["expected"]], [r for r in results if not r["expected"]]
    print(f"faults corrected: {sum(r['right'] for r in faults)} of {len(faults)}")
    print(f"left alone when nothing was wrong: {sum(r['right'] for r in others)} of {len(others)}")
    print(f"cost: ${sum(r['usd'] for r in results):.2f}")
    if len(results) == len(asks):
        text = json.dumps(results, indent=1, ensure_ascii=False) + "\n"
        (OUT / f"crew-{name}.json").write_text(text, encoding="utf-8")
    await model.close()
    await pool.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
