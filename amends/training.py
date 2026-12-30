"""A finished recall as training data, so that the agents can learn from what they got wrong.

A recall knows two things that are normally expensive to get: which past answers were wrong because of a wrong document,
and what the same agent answers to the same question with the right one. Every row here is a question from the corrected
world, the answer that won there, and for changed decisions also the answer that was given back then.

    uv run python -m amends.training airline-outage-a320 rows.jsonl     writes the rows to a file
    uv run python -m amends.training airline-outage-a320 --send         uploads them to Adaption's Adaptive Data and
                                                                        prints what a run would cost, without starting it

Sending needs ADAPTION_API_KEY. Writing the file needs nothing but the database.
"""

import asyncio
import sys
from collections import Counter
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import asyncpg
import httpx

from amends import config, db, ledger
from amends.canonical import stable
from amends.recall.engine import Correction
from amends.world import World
from worlds.registry import WORLDS


async def rows(pool: asyncpg.Pool, world: World, recall: asyncpg.Record) -> AsyncIterator[dict[str, Any]]:
    """Every changed decision, and as many that stayed right, so that nobody learns to change everything."""
    found = await pool.fetch(
        """select r.step_id, r.verdict, r.evidence from recall_steps r join steps s on s.world = r.world and s.id = r.step_id
           where r.recall_id = $1 and r.verdict in ('changed', 'unaffected') and s.agent = any($2)
           order by md5(r.step_id)""",
        recall["id"], [a.name for a in world.agents.values() if a.tested],
    )  # fmt: skip
    changed = [r for r in found if r["verdict"] == "changed"]
    kept = changed + [r for r in found if r["verdict"] == "unaffected"][: len(changed)]
    ids = [r["step_id"] for r in kept]
    steps, reads = await ledger.get_steps(pool, world.name, ids), await ledger.reads_of(pool, world.name, ids)
    every = [x for rs in reads.values() for x in rs]
    correction = Correction.of(recall["correction"])
    sources = {k: correction.apply(s) for k, s in (await ledger.sources_for(pool, world.name, every)).items()}
    passed_on = await ledger.passed_on_for(pool, world.name, every)
    moved = await pool.fetch(
        """select step_id, passed_on from recall_steps
           where recall_id = $1 and step_id = any($2) and verdict in ('changed', 'carried')""",
        recall["id"], list(passed_on),
    )  # fmt: skip
    passed_on |= {r["step_id"]: r["passed_on"] for r in moved}

    for r in sorted(kept, key=lambda r: r["step_id"]):
        step = steps[r["step_id"]]
        agent, slots = world.agents[step.agent], ledger.fill(reads[step.id], sources, passed_on)
        request, counts = agent.request(slots), Counter((r["evidence"] or {}).get("corrected", {}))
        answer, agree = step.output, None
        if r["verdict"] == "changed":
            winner, n = counts.most_common(1)[0]
            agree = round(n / counts.total(), 3)
            stored = await pool.fetch(
                "select output from samples where request_hash = $1 and pool = 'live' and idx < $2 order by idx",
                request.hash, counts.total(),
            )  # fmt: skip
            # The first answer that says what most of them say. A refusal has no key and is never taught.
            answer = next(s["output"] for s in stored if _key(agent, s["output"], slots) == winner)
        yield {
            "prompt": f"{request.system}\n\n{request.user}",
            "completion": stable(answer),
            "rejected": stable(step.output) if r["verdict"] == "changed" else None,
            "verdict": r["verdict"], "agreement": agree, "agent": step.agent, "step": step.id, "recall": recall["id"],
        }  # fmt: skip


def _key(agent: Any, output: dict[str, Any], slots: Any) -> str | None:
    try:
        return agent.key(output, slots)
    except KeyError:
        return None


async def as_jsonl(pool: asyncpg.Pool, world: World, recall: asyncpg.Record) -> str:
    return "".join([stable(r) + "\n" async for r in rows(pool, world, recall)])


class NotReady(Exception):
    pass


def _place_of(reply: dict[str, Any]) -> str:
    """Where the file lies. One page of Adaption's reference returns this key, another only the signed address."""
    if key := reply.get("s3_key"):
        return key
    address = urlparse(reply["upload_url"])
    path = unquote(address.path.lstrip("/"))
    return path.split("/", 1)[1] if (address.hostname or "").startswith("s3") else path


async def send(http: httpx.AsyncClient, name: str, data: bytes, *, run: bool = False) -> dict[str, Any]:
    """Upload the rows to Adaptive Data and ask what adapting them would cost. `run` really starts it."""

    async def call(method: str, path: str, **body: Any) -> dict[str, Any]:
        reply = await http.request(method, f"{config.ADAPTION_BASE_URL}{path}", json=body or None, headers={
            "authorization": f"Bearer {config.ADAPTION_API_KEY}"})  # fmt: skip
        reply.raise_for_status()
        return reply.json()

    place = await call("POST", "/datasets/upload/initiate", name=name, file_format="jsonl")
    # The address is signed for this one file. Our key must not travel with it.
    (await http.put(place["upload_url"], content=data)).raise_for_status()
    made = await call("POST", "/datasets/upload/complete", s3_key=_place_of(place), name=name, file_format="jsonl",
                      file_size_bytes=len(data))  # fmt: skip
    for _ in range(60):
        state = await call("GET", f"/datasets/{made['dataset_id']}/status")
        if state.get("status") in ("failed", "preprocessing_failed"):
            raise NotReady(f"Adaption could not read the rows: {state.get('error_data') or state['status']}")
        if state.get("row_count") is not None:
            break
        await asyncio.sleep(2)
    else:
        raise NotReady("Adaption is still reading the rows. Please try again later.")
    quote = await call(
        "POST", f"/datasets/{made['dataset_id']}/adapt",
        column_mapping={"prompt": "prompt", "completion": "completion"},
        recipe_specification={"recipes": {"deduplication": True}},
        # Invented facts would teach the agents the very thing that a recall repairs.
        brand_controls={"hallucination_mitigation": True, "length": "concise"},
        job_specification={"idempotency_key": name},
        estimate=not run,
    )  # fmt: skip
    return {"dataset": made["dataset_id"], "rows": state["row_count"], **quote}


async def main(recall_id: str, *options: str) -> None:
    pool = await db.connect(size=2)
    try:
        recall = await pool.fetchrow("select * from recalls where id = $1 and status = 'review'", recall_id)
        if recall is None:
            sys.exit("There is no finished recall with this name.")
        data = (await as_jsonl(pool, WORLDS[recall["world"]], recall)).encode()
    finally:
        await pool.close()
    if "--send" not in options:
        Path(options[0] if options else f"{recall_id}.jsonl").write_bytes(data)
        print(f"{data.count(b'\n')} rows written")
        return
    if not config.ADAPTION_API_KEY:
        sys.exit("Set ADAPTION_API_KEY in .env first. Without --send, the rows are written to a file.")
    async with httpx.AsyncClient(timeout=60) as http:
        print(await send(http, f"amends-{recall_id}", data, run="--run" in options))


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:]))
