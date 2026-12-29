"""Run the patch desk over real advisories, as they stood before their scores were corrected.

python -m worlds.patchdesk.build
"""

import asyncio
import json
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from amends import db
from amends.desk import Desk
from amends.runtime.model import AzureModel
from amends.world import Read, Source
from worlds.patchdesk.desk import POLICY, PROMPTS, WORLD, advisory, at

DATA = Path("data/patchdesk/advisories.json")
AREAS = "Parcel Fleet Depot Customs Billing Payroll Orders Returns Routing Partner".split()
KINDS = [
    ("portal", True, "customer names and addresses"), ("API gateway", True, "shipment records"),
    ("admin console", False, "staff accounts"), ("file server", False, "contracts and invoices"),
    ("status page", True, "nothing sensitive"), ("mobile back end", True, "customer locations"),
    ("build server", False, "source code"), ("reporting database", False, "sales figures"),
]  # fmt: skip
TEAMS = 40


def invent() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Give each advisory to a team's system. Each team gets a run of advisories that are close in time."""
    rng = random.Random(9)
    advisories = json.loads(DATA.read_text(encoding="utf-8"))
    for a in advisories:
        end = at(a["changed"]) if "changed" in a else at(a["published"]) + timedelta(days=1)
        a["decided"] = max(at(a["published"]), end - timedelta(days=1)) + timedelta(minutes=5)
        if "changed" in a and a["decided"] >= end:
            a["decided"] = end - timedelta(minutes=5)
    advisories.sort(key=lambda a: a["decided"])
    teams = [{"id": f"t{i + 1:02d}", "name": f"{AREAS[i % 10]} team {i // 10 + 1}"} for i in range(TEAMS)]
    cases = []
    for i, a in enumerate(advisories):
        # Five teams share each stretch of time, so a team's advisories fall in the same week or so.
        team = teams[(i // 25) * 5 + rng.randrange(5)] if i < TEAMS * 5 else rng.choice(teams)
        kind, public, data = rng.choices(KINDS, [5, 5, 2, 2, 2, 4, 2, 2])[0]
        cases.append({"id": f"v{i + 1:03d}", "team": team["id"], "advisory": a, "system": f"{team['name']} {kind}",
                      "public": public, "data": data})  # fmt: skip
    return teams, cases


async def handle(desk: Desk, case: dict[str, Any], log: list[tuple[datetime, str]]) -> None:
    a = case["advisory"]
    recent = [step for when, step in log if a["decided"] - when <= timedelta(days=7)]
    plan = [
        (
            "analyst",
            [Read("prompt", "source", "prompt/analyst", 1), Read("advisory", "source", f"advisory/{a['id']}", 1)],
        ),
        (
            "triage",
            [
                Read("prompt", "source", "prompt/triage", 1),
                Read("policy", "source", POLICY.id, 1),
                Read("system", "source", f"system/{case['id']}", 1),
                Read("advisory", "source", f"advisory/{a['id']}", 1),
                Read("facts", "step", f"{case['id']}/analyst"),
                *(Read("log", "step", s) for s in recent),
            ],
        ),
    ]
    for i, (name, reads) in enumerate(plan):
        await desk.step(name, case["id"], reads, at=a["decided"] + timedelta(seconds=i * 20))
    log.append((a["decided"], f"{case['id']}/triage"))


async def main() -> None:
    teams, cases = invent()
    pool = await db.connect(size=20)
    await db.migrate(pool)
    start = at("2026-11-30")
    model = AzureModel(pool)
    desk = Desk(pool, WORLD, model)
    await desk.publish(POLICY, *PROMPTS.values(), at=start)
    names = {t["id"]: t["name"] for t in teams}
    for c in cases:
        a = c["advisory"]
        await desk.publish(advisory(a, a["vector"], a["score"]), at=at(a["published"]))
        system = Source(
            f"system/{c['id']}", 1, "record", c["system"],
            f"{c['system']}. Runs the affected software. Internet-facing: {'yes' if c['public'] else 'no'}. Holds: {c['data']}.",
        )  # fmt: skip
        await desk.publish(system, at=start)
        await desk.open(c["id"], c["team"], names[c["team"]], at=a["decided"], meta={"cve": a["id"]})

    async def team(own: list[dict[str, Any]]) -> None:
        log: list[tuple[datetime, str]] = []
        for c in own:
            await handle(desk, c, log)

    await asyncio.gather(*(team([c for c in cases if c["team"] == t["id"]]) for t in teams))
    print("steps", await pool.fetchval("select count(*) from steps where world = $1", WORLD.name))
    await model.close()
    await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
