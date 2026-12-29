"""Postgres pool with JSON support."""

import json
from pathlib import Path

import asyncpg

from amends import config

SCHEMA = Path(__file__).with_name("schema.sql")


async def _setup(con: asyncpg.Connection) -> None:
    for name in ("json", "jsonb"):
        await con.set_type_codec(
            name,
            encoder=lambda v: json.dumps(v, ensure_ascii=False),
            decoder=json.loads,
            schema="pg_catalog",
        )


async def connect(url: str | None = None, *, size: int = 12) -> asyncpg.Pool:
    return await asyncpg.create_pool(url or config.DATABASE_URL, min_size=1, max_size=size, init=_setup)


async def migrate(pool: asyncpg.Pool) -> None:
    async with pool.acquire() as con:
        await con.execute("select pg_advisory_lock(4711)")
        try:
            await con.execute(SCHEMA.read_text(encoding="utf-8"))
        finally:
            await con.execute("select pg_advisory_unlock(4711)")
