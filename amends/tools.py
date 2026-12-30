"""What the Investigator can use. Everything here reads, except `try_edit`, which replays one person beside the record.

Each tool returns the text that the agent reads next and a small part for the screen. A wrong call is not a crash: the
agent gets a sentence that says what to do differently.
"""

import json
from dataclasses import dataclass
from typing import Any

import asyncpg

from amends import ledger
from amends.agents.helpers import Rejected, checked_edit
from amends.canonical import digest
from amends.recall.engine import Correction, Edit, Recall
from amends.recall.replay import Sampler
from amends.world import World

DOCUMENTS = ("policy", "bulletin", "prompt", "advisory")  # everything else is about a single case
MOST = 4000  # characters in a corrected document


@dataclass
class Result:
    text: str
    shown: dict[str, Any]


async def document(pool: asyncpg.Pool, world: World, id_: str, version: int) -> dict[str, Any] | None:
    row = await pool.fetchrow(
        "select id, version, kind, title, body, params from sources where world = $1 and id = $2 and version = $3",
        world.name, id_, version,
    )  # fmt: skip
    return dict(row) if row and row["kind"] in DOCUMENTS else None


async def search_documents(pool: asyncpg.Pool, world: World, a: dict[str, Any]) -> Result:
    rows = await pool.fetch(
        """select s.id, s.version, s.kind, s.title, ts_headline('english', s.body, q, 'MaxWords=28, MinWords=12') as part,
                  (select count(distinct t.case_id) from reads r join steps t on t.world = r.world and t.id = r.step_id
                   where r.world = s.world and r.kind = 'source' and r.ref_id = s.id and r.ref_version = s.version) as used
           from sources s, to_tsquery('english', replace(plainto_tsquery('english', $2)::text, '&', '|')) q
           where s.world = $1 and s.kind = any($3) and to_tsvector('english', s.title || ' ' || s.body) @@ q
           order by ts_rank(to_tsvector('english', s.title || ' ' || s.body), q) desc, s.id limit 5""",
        world.name, a["words"], list(DOCUMENTS),
    )  # fmt: skip
    if not rows:
        return Result("Nothing matches these words.", {"found": []})
    lines = []
    for r in rows:
        part = r["part"].replace("<b>", "").replace("</b>", "")
        lines.append(
            f"{r['id']} version {r['version']} ({r['kind']}, used in {r['used']} cases): {r['title']}\n  … {part} …"
        )
    return Result("\n".join(lines), {"found": [r["title"] for r in rows]})


async def read_document(pool: asyncpg.Pool, world: World, a: dict[str, Any]) -> Result:
    found = await document(pool, world, a["id"], a["version"])
    if found is None:
        raise Rejected("There is no document with this id and version.")
    return Result(
        f"{found['title']} ({found['kind']})\n{found['body']}", {"title": found["title"], "body": found["body"]}
    )


async def _cases_of(pool: asyncpg.Pool, world: World, reference: str) -> list[asyncpg.Record]:
    return await pool.fetch(
        """select c.id, c.subject_id, s.name from cases c join subjects s on s.world = c.world and s.id = c.subject_id
           where c.world = $1 and (lower(c.id) = lower($2) or lower(s.name) = lower($2)) order by c.opened_at limit 4""",
        world.name, reference.strip(),
    )  # fmt: skip


async def open_case(pool: asyncpg.Pool, world: World, a: dict[str, Any]) -> Result:
    cases = await _cases_of(pool, world, a["reference"])
    if not cases:
        raise Rejected("No case or person is called exactly that.")
    parts, decided = [], []
    for c in cases:
        ids = [
            r["id"]
            for r in await pool.fetch(
                "select id from steps where world = $1 and case_id = $2 order by occurred_at, id", world.name, c["id"]
            )
        ]
        steps = await ledger.get_steps(pool, world.name, ids)
        reads = await ledger.reads_of(pool, world.name, ids)
        sources = await ledger.sources_for(pool, world.name, [r for rs in reads.values() for r in rs])
        parts.append(f"CASE {c['id']}, {c['name']}, decided on {steps[ids[0]].occurred_at:%d %B %Y}")
        parts += [f"{s.title}: {s.body[:700]}" for s in sources.values() if s.kind not in DOCUMENTS]
        for i in ids:
            s, used = steps[i], [r for r in reads[i] if r.kind == "source"]
            docs = ", ".join(
                f"{r.ref_id} version {r.ref_version}"
                for r in used
                if sources[r.ref_id, r.ref_version].kind in DOCUMENTS
            )
            result = f" RESULT: {world.label(s.outcome)}." if s.outcome else ""
            parts.append(
                f"Agent {s.agent} read {docs or 'no document'} and wrote: {json.dumps(s.output, ensure_ascii=False)}{result}"
            )
            if s.outcome:
                decided.append({"case": c["id"], "label": world.label(s.outcome)})
        parts.append("")
    return Result("\n".join(parts), {"name": cases[0]["name"], "person": cases[0]["subject_id"], "decided": decided})


async def find_cases(pool: asyncpg.Pool, world: World, a: dict[str, Any]) -> Result:
    rows = await pool.fetch(
        """with used as (select distinct t.case_id from reads r join steps t on t.world = r.world and t.id = r.step_id
                         where r.world = $1 and r.kind = 'source' and r.ref_id = $2 and r.ref_version = $3),
                all_ as (select s.case_id, s.subject_id, s.outcome, right(q."user", 700) as facts from steps s
                         join used u on u.case_id = s.case_id join requests q on q.hash = s.request_hash
                         where s.world = $1 and s.outcome is not null)
           select a.*, n.name, (select count(*) from used) as used from all_ a
           join subjects n on n.world = $1 and n.id = a.subject_id
           order by ts_rank(to_tsvector('english', a.facts),
                            to_tsquery('english', replace(plainto_tsquery('english', $4)::text, '&', '|'))) desc, a.case_id
           limit 6""",
        world.name, a["id"], a["version"], a["words"],
    )  # fmt: skip
    if not rows:
        raise Rejected("No case was decided with this document. Check its id and version.")
    lines = [f"{rows[0]['used']} cases were decided with this document. The closest ones:"]
    lines += [
        f"CASE {r['case_id']}, {r['name']}. RESULT: {world.label(r['outcome'])}. Facts: {r['facts']}" for r in rows
    ]
    return Result("\n\n".join(lines), {"used": rows[0]["used"], "cases": [r["case_id"] for r in rows]})


def correction(doc: dict[str, Any], body: str) -> Correction:
    return Correction((Edit(doc["id"], doc["version"], body, doc["params"]),))


async def try_edit(
    pool: asyncpg.Pool, world: World, sampler: Sampler, a: dict[str, Any], kinds: tuple[str, ...]
) -> Result:
    """The real engine on one person. The agent's idea about the cause is tested before anybody else is checked."""
    doc = await document(pool, world, a["id"], a["version"])
    body = checked_edit(a, doc, kinds, MOST)
    cases = await _cases_of(pool, world, a["reference"])
    if not cases:
        raise Rejected("No case or person is called exactly that.")
    who = cases[0]
    recall = Recall(pool, world, correction(doc, body), sampler, subjects=[who["subject_id"]])
    settled = await recall.run()
    rows = []
    for i, s in settled.items():
        step = recall.steps[i]
        if step.outcome is None:
            continue
        counts = s.evidence.get("corrected", {})
        rows.append({
            "case": step.case_id, "was": world.label(step.outcome), "verdict": s.verdict,
            "now": world.label(s.outcome) if s.outcome else None, "answers": sum(counts.values()),
            "agree": max(counts.values(), default=0),
        })  # fmt: skip
    if not rows:
        raise Rejected("No decision about this person used that document. Try another person.")
    words = {
        "unaffected": "the result stays the same", "same_input": "nothing it read has changed",
        "unstable": "the new answers do not agree with each other", "cannot_replay": "it cannot be replayed",
    }  # fmt: skip
    text = [
        f"Case {r['case']}: was {r['was']}; "
        + (
            f"now {r['now']} in {r['agree']} of {r['answers']} answers"
            if r["verdict"] == "changed"
            else words[r["verdict"]]
        )
        for r in rows
    ]
    shown = {
        "name": who["name"],
        "person": who["subject_id"],
        "rows": rows,
        "changed": any(r["verdict"] == "changed" for r in rows),
        "body": digest(body),
    }
    return Result(f"Replay of {who['name']} with your edit:\n" + "\n".join(text), shown)
