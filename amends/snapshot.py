"""Save the ledger and the stored answers to small files, and load them into an empty database.

    python -m amends.snapshot save | load | send

With the files loaded, every ready-made recall runs without a model key and without cost.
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


async def main() -> None:
    pool = await db.connect(size=2)
    await db.migrate(pool)
    await {"save": save, "load": load, "send": send}[sys.argv[1]](pool)
    await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
