"""Spending limits. Every model call is priced and counted."""

import asyncpg

from amends import config


class BudgetSpent(Exception):
    pass


def price(model: str, tokens_in: int, tokens_out: int) -> float:
    a, b = config.PRICES[model]
    return (tokens_in * a + tokens_out * b) / 1e6


async def check(pool: asyncpg.Pool, purpose: str) -> None:
    row = await pool.fetchrow(
        """select coalesce(sum(usd), 0)::float as total,
                  coalesce(sum(usd) filter (where purpose = 'visitor' and day = current_date), 0)::float as visitors
           from spend"""
    )
    if row["total"] >= config.BUDGET_TOTAL_USD:
        raise BudgetSpent("total")
    if purpose == "visitor" and row["visitors"] >= config.BUDGET_VISITOR_DAY_USD:
        raise BudgetSpent("visitor")


async def charge(pool: asyncpg.Pool, purpose: str, usd: float) -> None:
    await pool.execute(
        """insert into spend(day, purpose, calls, usd) values (current_date, $1, 1, $2::float8::numeric)
           on conflict (day, purpose) do update set calls = spend.calls + 1, usd = spend.usd + excluded.usd""",
        purpose,
        usd,
    )
