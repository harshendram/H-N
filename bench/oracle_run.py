"""Compare a full recall with the hand-coded policy, for every reached claim. Costs nothing.

python -m bench.oracle_run
"""

import asyncio
import json
from pathlib import Path

from amends import db
from worlds.airline.oracle import FLIGHTS, expenses

NEW_RULES = {"outage": {"outage_controllable": True}, "meals": {"meal_hours": 3}}


async def main() -> None:
    pool = await db.connect(size=2)
    out = {}
    for key, new_rule in NEW_RULES.items():
        recall = await pool.fetchval(
            """select id from recalls where id like $1 and purpose = 'showcase' and status = 'review'
               order by created_at desc limit 1""",
            f"airline-{key}-%",
        )
        if recall is None:
            continue
        rows = await pool.fetch(
            """select s.case_id, s.outcome, r.verdict, r.outcome as new, f.passed_on as facts, c.meta
               from recall_steps r join steps s on s.world = r.world and s.id = r.step_id
               join steps f on f.world = r.world and f.id = s.case_id || '/reader'
               join cases c on c.world = r.world and c.id = s.case_id
               where r.recall_id = $1 and s.outcome is not null""",
            recall,
        )
        n = {"reached": len(rows), "agent_broke_policy": 0, "should_change": 0, "found": 0, "to_person": 0, "missed": 0,
             "wrongly_changed": 0, "amount_right": 0}  # fmt: skip
        for r in rows:
            flight, got = FLIGHTS[r["meta"]["flight"]], r["outcome"]["expenses"]
            low, high = expenses(r["facts"], flight)
            if not low <= got <= high:  # the desk had already made a mistake of its own here
                n["agent_broke_policy"] += 1
                continue
            low, high = expenses(r["facts"], flight, **new_rule)
            should = not low <= got <= high
            changed = r["verdict"] == "changed" and r["new"]["expenses"] != got
            n["should_change"] += should
            if should and changed:
                n["found"] += 1
                n["amount_right"] += low <= r["new"]["expenses"] <= high
            elif should:
                n["to_person" if r["verdict"] in ("unstable", "cannot_replay") else "missed"] += 1
            elif changed:
                n["wrongly_changed"] += 1
        out[key] = {"recall": recall, **n}
        print(key, n)
    Path("bench/results").mkdir(parents=True, exist_ok=True)
    Path("bench/results/oracle.json").write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")
    await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
