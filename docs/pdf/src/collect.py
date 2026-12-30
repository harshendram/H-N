"""Collect what the figures show from the loaded snapshot, and write it to figures.json. Asks no model, changes nothing.

    uv run python -m amends.snapshot load        (once, into the database of DATABASE_URL)
    uv run python docs/pdf/src/collect.py

The recalls run again from the stored answers, exactly as in bench/verify.py, on a connection that cannot write.
"""

import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

import asyncpg

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))

from amends import config, db, ledger  # noqa: E402
from amends.api.app import preset  # noqa: E402
from amends.recall import engine  # noqa: E402
from amends.recall.engine import Correction, Recall  # noqa: E402
from amends.recall.replay import Sampler  # noqa: E402
from amends.runtime.model import NoKey  # noqa: E402
from worlds.registry import CORRECTIONS, WORLDS  # noqa: E402

CASE = "c247"  # Samir Quintero, the case that the guide on the website tells


class Counting(Sampler):
    """Notes how many answers to each question the recall really used."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.used: dict[str, int] = {}

    async def take(self, agent, slots, request, n):
        self.used[request.hash] = max(n, self.used.get(request.hash, 0))
        return await super().take(agent, slots, request, n)


class Offline:
    async def answer(self, request, *, purpose):
        raise NoKey


async def nothing(con, request):
    return request.hash


async def main() -> None:
    pool = await asyncpg.create_pool(
        config.DATABASE_URL,
        min_size=1,
        max_size=8,
        init=db._setup,
        server_settings={"default_transaction_read_only": "on"},
    )
    ledger.save_request = nothing  # every question is in the ledger already, and this connection cannot write
    out: dict = {"looks": {}, "answers": {}, "recalls": {}}
    looks: list[dict] = []
    cut_of = engine.benjamini_hochberg

    def watched(p_values, q):  # the engine's own cut, noted down on its way
        cut = cut_of(p_values, q)
        looks.append({"q": q, "p": sorted(round(p, 6) for p in p_values), "cut": round(cut, 6)})
        return cut

    engine.benjamini_hochberg = watched
    for world, corrections in CORRECTIONS.items():
        for key, ready in corrections.items():
            looks.clear()
            sampler = Counting(pool, Offline(), purpose="figures")
            recall = Recall(pool, WORLDS[world], Correction.of(await preset(pool, world, ready)), sampler)
            settled = await recall.run()
            name, needed = f"{world}-{key}", Counter()
            for s in settled.values():
                if recall.steps[s.step_id].outcome is not None and "corrected" in s.evidence:
                    needed[sum(s.evidence["corrected"].values())] += 1
            cost = await pool.fetchrow(
                """select count(*) n, sum(s.tokens_in * p.a + s.tokens_out * p.b)::float / 1e6 usd from samples s
                   join unnest($1::text[], $2::int[]) u(hash, n) on u.hash = s.request_hash and s.idx < u.n
                   join requests r on r.hash = s.request_hash
                   join unnest($3::text[], $4::float8[], $5::float8[]) p(model, a, b) on p.model = r.model
                   where s.pool = 'live'""",
                list(sampler.used), list(sampler.used.values()), list(config.PRICES),
                [a for a, _ in config.PRICES.values()], [b for _, b in config.PRICES.values()],
            )  # fmt: skip
            out["looks"][name] = [dict(x) for x in looks]
            out["answers"][name] = dict(sorted(needed.items()))
            out["recalls"][name] = {
                "steps": len(settled), "waves": max(s.wave for s in settled.values()),
                "people": len({recall.steps[i].subject_id for i in settled}),
                "decisions": sum(recall.steps[i].outcome is not None for i in settled),
                "answers_used": cost["n"], "usd_from_nothing": round(cost["usd"], 2), "asked": sampler.count.asked,
            }  # fmt: skip
            if name == "airline-outage":
                out["case"] = await case(pool, recall, settled)
    out["rows"] = {
        t: await pool.fetchval(f"select count(*) from {t}")
        for t in ("sources", "subjects", "cases", "steps", "reads", "requests", "samples")
    }
    out["steps"] = {
        f"{r['world']}/{r['agent']}": r["n"]
        for r in await pool.fetch("select world, agent, count(*) n from steps group by 1, 2 order by 1, 2")
    }
    await pool.close()
    (HERE / "figures.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    print({k: v for k, v in out.items() if k in ("rows", "answers", "recalls", "case")})


async def case(pool, recall, settled) -> dict:
    who = await pool.fetchval("select subject_id from cases where world = 'airline' and id = $1", CASE)
    steps = await pool.fetch(
        """select id, case_id, agent, occurred_at from steps where world = 'airline' and subject_id = $1
           order by occurred_at, id""",
        who,
    )
    reads = await ledger.reads_of(pool, "airline", [s["id"] for s in steps])
    label = WORLDS["airline"].label
    found = []
    for s in steps:
        r = settled.get(s["id"])
        found.append({
            "id": s["id"], "case": s["case_id"], "agent": s["agent"], "day": f"{s['occurred_at']:%d %B %Y}",
            "reads": [f"{x.kind}:{x.ref_id}" for x in reads[s["id"]]],
            "verdict": r and r.verdict, "wave": r and r.wave, "via": r and r.via, "p": r and r.evidence.get("p"),
            "corrected": named(label, r and r.evidence.get("corrected")),
            "original": named(label, r and r.evidence.get("control")),
        })  # fmt: skip
    return {
        "person": await pool.fetchval("select name from subjects where world = 'airline' and id = $1", who),
        "steps": found,
    }


def named(label, counts):
    if not counts:
        return None
    out = {}
    for key, n in counts.items():
        value = json.loads(key)
        try:
            out[label(value)] = n
        except (KeyError, TypeError):
            out[", ".join(str(v) for v in value.values()) if isinstance(value, dict) else str(value)] = n
    return out


if __name__ == "__main__":
    asyncio.run(main())
