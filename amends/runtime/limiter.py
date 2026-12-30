"""A request limiter shared by every worker through the database."""

import asyncio
import random

import asyncpg

START_PER_MINUTE = 90.0
ADAPTION_PER_MINUTE = 23.0  # its free plan allows 25
# Requests that background work must leave, so that a waiting visitor always goes first. At most half of what fits.
KEPT_FOR_VISITORS = 3.0

_TAKE = """
update limiter set
  tokens = least(per_minute / 6, tokens + extract(epoch from clock_timestamp() - updated_at) * per_minute / 60) - 1,
  updated_at = clock_timestamp()
where model = $1
  and least(per_minute / 6, tokens + extract(epoch from clock_timestamp() - updated_at) * per_minute / 60)
      >= 1 + least($2, per_minute / 12)
returning tokens
"""


async def take(pool: asyncpg.Pool, model: str, *, visitor: bool = True) -> None:
    """Wait for permission to send one request."""
    while True:
        if await pool.fetchval(_TAKE, model, 0.0 if visitor else KEPT_FOR_VISITORS) is not None:
            return
        rate = await pool.fetchval("select per_minute from limiter where model = $1", model)
        if rate is None:
            await pool.execute(
                "insert into limiter(model, tokens, per_minute) values ($1, 3, $2) on conflict do nothing",
                model,
                ADAPTION_PER_MINUTE if model.startswith("adaption/") else START_PER_MINUTE,
            )
            continue
        await asyncio.sleep(60 / rate * random.uniform(0.5, 1.5))


async def learn(pool: asyncpg.Pool, model: str, limit_per_minute: float) -> None:
    """Follow the limit that the provider reports, with a small margin."""
    await pool.execute(
        "update limiter set per_minute = $2 where model = $1 and abs(per_minute - $2) > 0.5",
        model,
        limit_per_minute * 0.93,
    )


async def pause(pool: asyncpg.Pool, model: str, seconds: float) -> None:
    """The provider said no. Nobody sends until the pause is over."""
    await pool.execute(
        "update limiter set tokens = least(tokens, 0) - $2 * per_minute / 60, updated_at = clock_timestamp() where model = $1",
        model,
        min(seconds, 20.0),
    )
