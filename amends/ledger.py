"""Recording what agents did, and rebuilding exactly what they saw."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import asyncpg

from amends.world import Agent, Read, Request, Slots, Source


class CannotRebuild(Exception):
    pass


@dataclass(frozen=True)
class Step:
    id: str
    case_id: str
    subject_id: str
    agent: str
    occurred_at: datetime
    request_hash: str
    output: dict[str, Any]
    passed_on: Any
    outcome: dict[str, Any] | None


SourceKey = tuple[str, int]


def fill(reads: Iterable[Read], sources: Mapping[SourceKey, Source], passed_on: Mapping[str, Any]) -> Slots:
    """Turn recorded reads back into the values the agent saw."""
    slots: Slots = {}
    for read in reads:
        try:
            value = sources[read.ref_id, read.ref_version] if read.kind == "source" else passed_on[read.ref_id]
        except KeyError as missing:
            raise CannotRebuild(f"missing {read.kind} {missing}") from None
        slots.setdefault(read.slot, []).append(value)
    return slots


def source_from(row: Mapping[str, Any]) -> Source:
    return Source(row["id"], row["version"], row["kind"], row["title"], row["body"], row["params"])


async def save_source(con: Any, world: str, source: Source, published_at: datetime) -> None:
    await con.execute(
        """insert into sources(world, id, version, kind, title, body, params, published_at)
           values ($1,$2,$3,$4,$5,$6,$7,$8) on conflict do nothing""",
        world, source.id, source.version, source.kind, source.title, source.body, source.params, published_at,
    )  # fmt: skip


async def save_request(con: Any, request: Request) -> str:
    key = request.hash
    await con.execute(
        """insert into requests(hash, model, effort, system, "user", schema) values ($1,$2,$3,$4,$5,$6)
           on conflict do nothing""",
        key, request.model, request.effort, request.system, request.user, request.schema,
    )  # fmt: skip
    return key


async def record(
    pool: asyncpg.Pool,
    world: str,
    agent: Agent,
    *,
    step_id: str,
    case_id: str,
    subject_id: str,
    occurred_at: datetime,
    reads: list[Read],
    slots: Slots,
    request: Request,
    output: dict[str, Any],
) -> Step:
    """Save one finished step with everything it read, in one transaction."""
    passed_on = agent.pass_on(output, slots)
    outcome = agent.outcome(output, slots) if agent.outcome else None
    async with pool.acquire() as con, con.transaction():
        key = await save_request(con, request)
        await con.execute(
            """insert into steps(world, id, case_id, subject_id, agent, occurred_at, request_hash, output,
                                 passed_on, outcome)
               values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10) on conflict do nothing""",
            world, step_id, case_id, subject_id, agent.name, occurred_at, key, output, passed_on, outcome,
        )  # fmt: skip
        await con.executemany(
            """insert into reads(world, step_id, pos, slot, kind, ref_id, ref_version)
               values ($1,$2,$3,$4,$5,$6,$7) on conflict do nothing""",
            [(world, step_id, i, r.slot, r.kind, r.ref_id, r.ref_version) for i, r in enumerate(reads)],
        )
    return Step(step_id, case_id, subject_id, agent.name, occurred_at, key, output, passed_on, outcome)


async def reads_of(pool: Any, world: str, step_ids: list[str]) -> dict[str, list[Read]]:
    rows = await pool.fetch(
        "select * from reads where world = $1 and step_id = any($2) order by step_id, pos", world, step_ids
    )
    out: dict[str, list[Read]] = {s: [] for s in step_ids}
    for r in rows:
        out[r["step_id"]].append(Read(r["slot"], r["kind"], r["ref_id"], r["ref_version"]))
    return out


async def sources_for(pool: Any, world: str, reads: Iterable[Read]) -> dict[SourceKey, Source]:
    keys = {(r.ref_id, r.ref_version) for r in reads if r.kind == "source"}
    rows = await pool.fetch(
        """select s.* from sources s join unnest($2::text[], $3::int[]) as k(id, version)
           on s.id = k.id and s.version = k.version where s.world = $1""",
        world, [k[0] for k in keys], [k[1] for k in keys],
    )  # fmt: skip
    return {(r["id"], r["version"]): source_from(r) for r in rows}


async def passed_on_for(pool: Any, world: str, reads: Iterable[Read]) -> dict[str, Any]:
    ids = list({r.ref_id for r in reads if r.kind == "step"})
    rows = await pool.fetch("select id, passed_on from steps where world = $1 and id = any($2)", world, ids)
    return {r["id"]: r["passed_on"] for r in rows}


async def get_steps(pool: Any, world: str, step_ids: list[str]) -> dict[str, Step]:
    rows = await pool.fetch("select * from steps where world = $1 and id = any($2)", world, step_ids)
    return {
        r["id"]: Step(
            r["id"], r["case_id"], r["subject_id"], r["agent"], r["occurred_at"], r["request_hash"],
            r["output"], r["passed_on"], r["outcome"],
        )
        for r in rows
    }  # fmt: skip


async def people_who_read(pool: Any, world: str, source_id: str, version: int, most: int) -> list[str]:
    """People with at least one decision that read this source, picked at random but the same way every time."""
    rows = await pool.fetch(
        """select subject_id from (
             select distinct s.subject_id from reads r join steps s on s.world = r.world and s.id = r.step_id
             where r.world = $1 and r.kind = 'source' and r.ref_id = $2 and r.ref_version = $3) x
           order by md5(subject_id || 'visitor') limit $4""",
        world, source_id, version, most,
    )  # fmt: skip
    return [r["subject_id"] for r in rows]
