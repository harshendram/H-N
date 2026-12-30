"""Save the ledger and the stored answers to small files, and load them into an empty database.

    python -m amends.snapshot save | load | send
    python -m amends.snapshot keep CREW...

With the files loaded, every ready-made recall runs without a model key and without cost. `keep` also saves finished runs
of the crew, exactly as the real model produced them, so that visitors can replay them without a key.
"""

import asyncio
import gzip
import json
import sys
from collections.abc import AsyncIterator
from datetime import datetime
from pathlib import Path

import asyncpg

from amends import db, parcel

FOLDER = Path(__file__).resolve().parent.parent / "data" / "snapshot"
# Parents first. The order inside a file is fixed, so the same data always gives the same file.
TABLES = {
    "sources": "world, id, version",
    "subjects": "world, id",
    "cases": "world, id",
    "requests": "hash",
    "steps": "world, id",
    "reads": "world, step_id, pos",
    "samples": "request_hash, pool, idx",
}


async def pack(pool: asyncpg.Pool) -> AsyncIterator[tuple[str, bytes]]:
    for table, order in TABLES.items():
        rows = await pool.fetch(f"select * from {table} order by {order}")
        lines = [
            json.dumps(dict(r), ensure_ascii=False, default=datetime.isoformat, separators=(",", ":")) for r in rows
        ]
        data = gzip.compress("\n".join(lines).encode(), compresslevel=9, mtime=0)
        print(f"{table}: {len(rows)} rows, {len(data) / 1e6:.2f} MB")
        yield f"{table}.jsonl.gz", data


async def save(pool: asyncpg.Pool) -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    async for name, data in pack(pool):
        (FOLDER / name).write_bytes(data)


async def send(pool: asyncpg.Pool) -> None:
    """Print the files into the log, for containers without a disk. See amends/parcel.py."""
    async for name, data in pack(pool):
        parcel.send(name, data)


async def load(pool: asyncpg.Pool) -> None:
    for table in TABLES:
        path = FOLDER / f"{table}.jsonl.gz"
        if not path.exists():
            continue
        types = {
            r["column_name"]: r["data_type"]
            for r in await pool.fetch(
                "select column_name, data_type from information_schema.columns where table_name = $1 "
                "and table_schema = 'public' order by ordinal_position",
                table,
            )
        }
        times = [c for c, t in types.items() if t.startswith("timestamp")]

        rows = []
        for line in filter(None, gzip.decompress(path.read_bytes()).decode().split("\n")):
            row = json.loads(line)
            for c in times:
                row[c] = datetime.fromisoformat(row[c])
            rows.append(tuple(row[c] for c in types))
        async with pool.acquire() as con, con.transaction():
            await con.execute(f"create temp table incoming (like {table} including defaults) on commit drop")
            await con.copy_records_to_table("incoming", records=rows, columns=list(types))
            done = await con.execute(f"insert into {table} select * from incoming on conflict do nothing")
        print(f"{table}: {len(rows)} rows, {done.split()[-1]} new")


RUNS = "crews.jsonl.gz"


async def keep(pool: asyncpg.Pool) -> None:
    lines = []
    published = {
        json.loads(line)["request_hash"]
        for line in gzip.decompress((FOLDER / "samples.jsonl.gz").read_bytes()).decode().split("\n")
    }
    for crew_id in sys.argv[2:]:
        crew = await pool.fetchrow("select * from crews where id = $1 and status in ('ready', 'declined')", crew_id)
        log = await pool.fetch(
            "select key, agent, kind, say, data, worker, at from crew_log where crew_id = $1 order by seq", crew_id
        )
        # Answers that the recall of this run needs and that the other files do not have.
        needed = await pool.fetchval(
            """select coalesce(array_agg(distinct hash), '{}') from recall_steps,
               jsonb_array_elements_text(coalesce(evidence -> 'requests', '[]')) as hash where recall_id = $1""",
            crew["recall_id"],
        )
        answers = await pool.fetch(
            "select * from samples where request_hash = any($1::text[]) and pool = 'live' order by request_hash, idx",
            sorted(set(needed) - published),
        )
        questions = await pool.fetch(
            "select * from requests where hash = any($1::text[]) order by hash",
            [r["data"]["question"] for r in log if r["data"].get("question")] + [a["request_hash"] for a in answers],
        )
        kept = {k: crew[k] for k in ("id", "world", "report", "status", "correction", "recall_id", "created_at")}
        title = await pool.fetchval("select title from recalls where id = $1", crew["recall_id"])
        lines.append(json.dumps(
            kept
            | {"title": title, "log": [dict(r) for r in log]}
            | {"questions": [dict(r) for r in questions], "answers": [dict(r) for r in answers]},
            ensure_ascii=False, default=datetime.isoformat, separators=(",", ":"),
        ))  # fmt: skip
        print(f"{crew_id}: {crew['status']}, {len(log)} lines, {len(answers)} answers, {crew['report'][:60]}")
    (FOLDER / RUNS).write_bytes(gzip.compress("\n".join(lines).encode(), compresslevel=9, mtime=0))


async def load_runs(pool: asyncpg.Pool) -> None:
    """Put the kept runs next to the recall that they led to. If nobody has run it here, it is started from stored answers."""
    if not (FOLDER / RUNS).exists():
        return
    when = datetime.fromisoformat
    for line in gzip.decompress((FOLDER / RUNS).read_bytes()).decode().split("\n"):
        run = json.loads(line)
        async with pool.acquire() as con, con.transaction():
            recall_id = None
            if run["correction"]:
                recall_id = await con.fetchval(
                    """select id from recalls where world = $1 and purpose = 'showcase' and status = 'review'
                       and correction -> 'edits' = $2 order by finished_at desc limit 1""",
                    run["world"], run["correction"]["edits"],
                )  # fmt: skip
            if run["correction"] and not recall_id:
                recall_id = run["recall_id"]
                await con.execute(
                    """insert into recalls(id, world, purpose, title, correction) values ($1, $2, 'visitor', $3, $4)
                       on conflict do nothing""",
                    recall_id, run["world"], run["title"], run["correction"],
                )  # fmt: skip
            await con.executemany(
                """insert into requests(hash, model, effort, system, "user", schema) values ($1, $2, $3, $4, $5, $6)
                   on conflict do nothing""",
                [[q[k] for k in ("hash", "model", "effort", "system", "user", "schema")] for q in run["questions"]],
            )
            columns = ("request_hash", "pool", "idx", "output", "tokens_in", "tokens_out", "latency_ms")
            await con.executemany(
                """insert into samples(request_hash, pool, idx, output, tokens_in, tokens_out, latency_ms)
                   values ($1, $2, $3, $4, $5, $6, $7) on conflict do nothing""",
                [[a[k] for k in columns] for a in run["answers"]],
            )
            new = await con.fetchval(
                """insert into crews(id, world, purpose, report, status, correction, recall_id, created_at, finished_at)
                   values ($1, $2, 'showcase', $3, $4, $5, $6, $7, $8) on conflict do nothing returning id""",
                run["id"], run["world"], run["report"], run["status"], run["correction"], recall_id,
                when(run["created_at"]), when(run["log"][-1]["at"]),
            )  # fmt: skip
            if new:
                await con.executemany(
                    "insert into crew_log(crew_id, key, agent, kind, say, data, worker, at) values ($1,$2,$3,$4,$5,$6,$7,$8)",
                    [
                        (run["id"], r["key"], r["agent"], r["kind"], r["say"], r["data"], r["worker"], when(r["at"]))
                        for r in run["log"]
                    ],
                )
        print(f"crew {run['id']}: {'new' if new else 'already here'}, recall {recall_id}")


async def main() -> None:
    pool = await db.connect(size=2)
    await db.migrate(pool)
    await {"save": save, "load": load, "send": send, "keep": keep}[sys.argv[1]](pool)
    if sys.argv[1] == "load":
        await load_runs(pool)
    await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
