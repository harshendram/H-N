"""Questions to the Examiner, the Correspondent and the Proofreader, and the memory of their answers.

The crew asks them on its own, and a visitor can ask them with a click. Both ways end here, so nothing is paid twice.
"""

from collections.abc import Callable
from typing import Any

import asyncpg

from amends.agents import helpers
from amends.agents.helpers import Rejected
from amends.runtime.model import Answer, Model
from amends.world import Request, World

DRAFTS = 3


async def ask(model: Model, request: Request, check: Callable[[dict[str, Any]], None], purpose: str) -> Answer:
    """Up to three tries for an answer that passes the check."""
    for left in (2, 1, 0):
        answer = await model.answer(request, purpose=purpose)
        try:
            check(answer.output)
            return answer
        except Rejected:
            if not left:
                raise
    raise AssertionError


async def _kept(pool: asyncpg.Pool, key: str) -> dict[str, Any] | None:
    return await pool.fetchval("select value from kv where key = $1", key)


async def _keep(pool: asyncpg.Pool, key: str, value: dict[str, Any]) -> None:
    await pool.execute("insert into kv(key, value) values ($1, $2) on conflict do nothing", key, value)


async def first_edit(pool: Any, row: Any) -> dict[str, Any]:
    """The first corrected source, before and after, for people to read."""
    edit = row["correction"]["edits"][0]
    old = await pool.fetchrow(
        "select title, body from sources where world = $1 and id = $2 and version = $3",
        row["world"], edit["source_id"], edit["version"],
    )  # fmt: skip
    return {"id": edit["source_id"], "title": old["title"], "before": old["body"], "after": edit["body"],
            "edits": len(row["correction"]["edits"])}  # fmt: skip


def short(value: Any) -> str:
    return (", ".join(f"{k}: {v}" for k, v in value.items()) if isinstance(value, dict) else str(value))[:160]


async def examine(
    pool: asyncpg.Pool, model: Model, recall_id: str, step_id: str, purpose: str
) -> dict[str, Any] | None:
    """Why could this decision not be settled? None if there is nothing to explain."""
    evidence = await pool.fetchval(
        "select evidence from recall_steps where recall_id = $1 and step_id = $2", recall_id, step_id
    )
    if not evidence or "requests" not in evidence:
        return None
    old, new = evidence["requests"]
    texts = {}
    for key in (old, new):
        rows = await pool.fetch(
            "select output from samples where request_hash = $1 and pool = 'live' order by idx limit 6", key
        )
        texts[key] = [r["output"].get("reason") or short(r["output"]) for r in rows]
    question = await pool.fetchval('select "user" from requests where hash = $1', new)
    request = helpers.examine_request(question, texts[new], texts[old])
    if kept := await _kept(pool, f"examine/{request.hash}"):
        return kept
    answer = await model.answer(request, purpose=purpose)
    await _keep(pool, f"examine/{request.hash}", answer.output)
    return answer.output


async def letter(
    pool: asyncpg.Pool, writer: Model, reader: Model, world: World, row: Any, group: str, purpose: str
) -> dict[str, Any]:
    """One letter for a whole group. The Proofreader sends it back until it has nothing left to object to."""
    source = await first_edit(pool, row)
    facts = (row["title"], source["before"], source["after"], group)
    first = request = helpers.letter_request(world.title, *facts)
    key = f"letter/{first.hash}"
    if kept := await _kept(pool, key):
        return kept
    for _ in range(DRAFTS):
        written = (await ask(writer, request, helpers.checked_letter, purpose)).output
        read = (await reader.answer(helpers.proofread_request(*facts, written), purpose=purpose)).output
        problems = helpers.real_problems(read, written)
        if not problems:
            await _keep(pool, key, written)
            return written
        request = helpers.again_request(first, written, problems)
    raise Rejected("No draft passed the proofreader, so a person has to write this letter.")


async def example(
    pool: asyncpg.Pool, world: str, recall_id: str, group: str, template: dict[str, Any]
) -> dict[str, str] | None:
    """The letter for the first person of the group. Code fills in the name, the amount and the cases."""
    who = await pool.fetchrow(
        """select s.name, r.amount, r.detail from remedies r join subjects s on s.world = $3 and s.id = r.subject_id
           where r.recall_id = $1 and r.grp = $2 order by r.subject_id limit 1""",
        recall_id, group, world,
    )  # fmt: skip
    if who is None:
        return None
    cases = [x["case"] for x in who["detail"]["lines"] if x["due"] != x["received"]]
    return helpers.fill_letter(template, name=who["name"], cents=who["amount"], claims=cases)
