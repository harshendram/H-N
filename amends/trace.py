"""One step, opened up: what the agent read, the exact question in both worlds, and every answer that counted.

Both questions are built again from the ledger, the same way as the engine builds them. If the question of the original
world does not match the stored one letter for letter, the trace says so.
"""

from typing import Any

import asyncpg

from amends import ledger
from amends.recall.engine import Correction
from amends.runtime.budget import price
from amends.world import Agent, Request, Slots, World


async def of_step(pool: asyncpg.Pool, world: World, recall: asyncpg.Record, step_id: str) -> dict[str, Any] | None:
    step = (await ledger.get_steps(pool, world.name, [step_id])).get(step_id)
    if step is None:
        return None
    found = await pool.fetchrow(
        "select verdict, via, wave, passed_on, evidence from recall_steps where recall_id = $1 and step_id = $2",
        recall["id"], step_id,
    )  # fmt: skip
    evidence = (found and found["evidence"]) or {}
    agent, reads = world.agents[step.agent], (await ledger.reads_of(pool, world.name, [step_id]))[step_id]
    sources = await ledger.sources_for(pool, world.name, reads)
    passed_on = await ledger.passed_on_for(pool, world.name, reads)
    moved = {
        r["step_id"]: r["passed_on"]
        for r in await pool.fetch(
            """select step_id, passed_on from recall_steps
               where recall_id = $1 and step_id = any($2) and verdict in ('changed', 'carried')""",
            recall["id"], list(passed_on),
        )
    }  # fmt: skip
    correction = Correction.of(recall["correction"])
    old = ledger.fill(reads, sources, passed_on)
    before = agent.request(old)
    new = ledger.fill(reads, {k: correction.apply(s) for k, s in sources.items()}, {**passed_on, **moved})
    after = agent.request(new)

    async def side(request: Request, slots: Slots, used: int) -> list[dict[str, Any]]:
        rows = await pool.fetch(
            """select output, tokens_in, tokens_out, latency_ms, created_at from samples
               where request_hash = $1 and pool = 'live' and idx < $2 order by idx""",
            request.hash, used,
        )  # fmt: skip
        return [
            {
                **_answer(agent, slots, r["output"]),
                "ms": r["latency_ms"], "tokens": [r["tokens_in"], r["tokens_out"]],
                "usd": round(price(request.model, r["tokens_in"], r["tokens_out"]), 6),
                # Only a visitor's recall has a start that can be compared with the time of an answer.
                "fresh": recall["purpose"] == "visitor" and r["created_at"] >= recall["created_at"],
            }
            for r in rows
        ]  # fmt: skip

    verdict = found and found["verdict"]
    asked = {name: sum(evidence.get(name, {}).values()) for name in ("corrected", "control")}
    if verdict == "carried" and not evidence.get("why"):
        asked["corrected"] = 1  # free text is written once and not compared
    corrected = None
    if found and after.hash != before.hash:
        answers = await side(after, new, asked["corrected"])
        corrected = {"hash": after.hash, "user": after.user, "answers": answers}
    recorded = {**_answer(agent, old, step.output), "ms": None, "tokens": None, "usd": None, "fresh": False}
    return {
        "id": step.id, "agent": step.agent, "at": step.occurred_at.isoformat(), "model": before.model,
        "effort": before.effort, "system": before.system, "matches": before.hash == step.request_hash,
        "verdict": verdict, "via": found and found["via"], "wave": found and found["wave"],
        "p": evidence.get("p"), "why": evidence.get("why"), "clear": evidence.get("clear"),
        "passed_on": {"old": step.passed_on, "new": found["passed_on"] if verdict in ("changed", "carried") else None},
        "reads": [
            {"kind": r.kind, "ref": r.ref_id, "slot": r.slot, "version": r.ref_version,
             "title": sources[r.ref_id, r.ref_version].title if r.kind == "source" else r.ref_id,
             "changed": (r.ref_id, r.ref_version) in correction.keys if r.kind == "source" else r.ref_id in moved}
            for r in reads
        ],
        "original": {"hash": before.hash, "user": before.user, "recorded": recorded,
                     "answers": await side(before, old, max(0, asked["control"] - 1))},
        "corrected": corrected,
    }  # fmt: skip


def _answer(agent: Agent, slots: Slots, output: dict[str, Any]) -> dict[str, Any]:
    """An answer and the key that the engine compares. Stored refusals have no key."""
    try:
        return {"output": output, "key": agent.key(output, slots)}
    except KeyError:
        return {"output": output, "key": None}
