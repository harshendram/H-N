"""The HTTP API. It reads the ledger, queues recalls and records approvals. It never calls the engine itself."""

import csv
import io
import json
import mimetypes
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import asyncpg
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from amends import briefs, config, crew, db, ledger, trace, training
from amends.agents import helpers
from amends.api import connect
from amends.recall import payments
from amends.recall.remedy import seal
from amends.runtime.budget import BudgetSpent
from amends.runtime.model import AzureModel, ModelDown, ModelRefused, NoKey
from worlds.registry import CORRECTIONS, EDITABLE, WORLDS

MAX_BODY = 4000  # characters in an edited source
DEFAULT_PEOPLE, MAX_PEOPLE = 15, 80  # how many people a visitor's own edit is tried on


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.pool = await db.connect(size=12)
    await db.migrate(app.state.pool)
    app.state.model = AzureModel(app.state.pool, attempts=3)
    async with server.session_manager.run():
        yield
    await app.state.model.close()
    await app.state.pool.close()


app = FastAPI(title="Amends", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
app.add_middleware(GZipMiddleware, minimum_size=1000)
mimetypes.add_type("application/gzip", ".bin")  # the models of the house are packed already, so not once more

SITE = Path(__file__).resolve().parents[2] / "web" / "dist"
_CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)


@app.middleware("http")
async def headers(request: Request, call_next: Any) -> Any:
    reply = await call_next(request)
    if not request.url.path.startswith("/api/docs"):  # the API explorer loads its scripts from a CDN
        reply.headers["content-security-policy"] = _CSP
    reply.headers["x-content-type-options"] = "nosniff"
    reply.headers["referrer-policy"] = "no-referrer"
    reply.headers["strict-transport-security"] = "max-age=31536000"
    # File names under /assets/ contain a hash of the content. An error there must not be kept: during a deployment, the
    # old and the new version answer side by side, and one does not know the files of the other.
    kept = request.url.path.startswith("/assets/") and reply.status_code < 400
    reply.headers["cache-control"] = "public, max-age=31536000, immutable" if kept else "no-cache"
    return reply


@app.exception_handler(asyncpg.DataError)
@app.exception_handler(UnicodeEncodeError)
async def unreadable(request: Request, error: Exception) -> JSONResponse:
    """Text or numbers that no database can store, such as a zero byte."""
    return JSONResponse({"detail": "This contains characters or numbers that cannot be used here."}, 422)


_seen: dict[tuple[str, str], deque[float]] = defaultdict(deque)


def visitor(request: Request) -> str:
    """On AWS the gateway sets this header itself, so a visitor cannot choose it."""
    return request.headers.get("x-visitor") or (request.client.host if request.client else "?")


def _allow(name: str, times: int, seconds: int, what: str = "Please wait a few minutes."):
    """At most `times` calls per visitor. Enough to stop a loop; the daily budget is the real limit."""

    def check(who: str) -> None:
        calls, now = _seen[name, who], time.monotonic()
        while calls and calls[0] < now - seconds:
            calls.popleft()
        if len(calls) >= times:
            raise HTTPException(429, f"Too many requests from this address. {what}")
        calls.append(now)
        if len(_seen) > 20_000:
            _seen.clear()

    return check


def limit(name: str, times: int, seconds: int):
    allow = _allow(name, times, seconds)

    def check(request: Request) -> None:
        allow(visitor(request))

    return check


# One visitor must not use up the model budget that all visitors share for the day.
own_edits = _allow("own", 12, 86_400, "Your own runs are used up for today. The ready-made corrections still work.")


def pool_of(request: Request) -> asyncpg.Pool:
    return request.app.state.pool


Pool = Annotated[asyncpg.Pool, Depends(pool_of)]


def world_of(name: str):
    if name not in WORLDS:
        raise HTTPException(404, "Unknown world")
    return WORLDS[name]


@app.options("/api/{path:path}", include_in_schema=False)
async def before(path: str) -> Response:
    """Browsers ask before they post from the website's own address. The gateway adds the answer's headers."""
    return Response(status_code=204)


@app.get("/api/health")
async def health(pool: Pool) -> dict[str, Any]:
    waiting = await pool.fetchval("select count(*) from recalls where status = 'queued'")
    return {"ok": True, "queued": waiting, "at": datetime.now(UTC).isoformat()}


@app.get("/api/budget")
async def budget_left(pool: Pool) -> dict[str, Any]:
    used = await pool.fetchval(
        "select coalesce(sum(usd), 0)::float from spend where purpose = 'visitor' and day = current_date"
    )
    left = max(0.0, 1 - used / config.BUDGET_VISITOR_DAY_USD)
    return {"left_share": round(left, 3), "open": left > 0}


_live: dict[str, Any] = {"until": 0.0}


@app.get("/api/system")
async def system(pool: Pool) -> dict[str, Any]:
    """What every part of the system is doing now. One query a second serves all viewers."""
    if _live["until"] > time.monotonic():
        return _live["is"]
    row = await pool.fetchrow(
        """select
             (select count(*) from recalls where status = 'queued') as queued,
             (select count(*) from recalls where status = 'running') as running,
             (select count(*) from recalls where status = 'review') as finished,
             (select count(*) from kv where key like 'worker/%' and at > now() - interval '15 seconds') as workers,
             (select count(distinct split_part(worker, '-', 1)) from recalls
                where status = 'running' and lease_until > now()) as busy,
             (select count(*) from steps) as steps,
             (select count(*) from samples) as answers,
             (select count(*) from samples where created_at > now() - interval '1 minute') as last_minute,
             (select coalesce(sum(calls), 0) from spend where day = current_date) as calls_today,
             (select per_minute from limiter where model = $1) as per_minute,
             (select count(*) from crews where created_at > now() - interval '15 minutes'
                and (status in ('queued', 'waiting') or status = 'working' and lease_until > now())) as crews,
             (select count(*) from outbox where state = 'pending') as unpaid,
             (select count(*) from bank_transfers) as paid,
             (select count(*) - count(distinct (split_part(key, '/', 1), subject_id)) from bank_transfers) as twice""",
        config.MEDIUM,
    )
    rate = round(row["per_minute"]) if row["per_minute"] else None
    _live.update(
        until=time.monotonic() + 1,
        **{
            "is": {
                **dict(row),
                "calls_today": int(row["calls_today"]),
                "per_minute": rate,
                "adaption": bool(config.ADAPTION_API_KEY),
            }
        },
    )
    return _live["is"]


@app.get("/api/worlds")
async def worlds(pool: Pool) -> list[dict[str, Any]]:
    rows = await pool.fetch(
        """select world, count(*) filter (where outcome is not null) as decisions, count(distinct subject_id) as people,
                  count(*) as steps, min(occurred_at) as first, max(occurred_at) as last from steps group by world"""
    )
    facts = {r["world"]: dict(r) for r in rows}
    return [
        {
            "name": w.name, "title": w.title, "money": w.money, "who": w.who, **facts.get(w.name, {}),
            "corrections": [{"key": k, "title": c["title"], "story": c["story"], "edits": len(c["edits"]),
                             "find": c["edits"][0][2], "replace": c["edits"][0][3]}
                            for k, c in CORRECTIONS[w.name].items()],
        }
        for w in WORLDS.values()
    ]  # fmt: skip


@app.get("/api/worlds/{name}/decisions")
async def decisions(name: str, pool: Pool) -> list[list[Any]]:
    """One short row per decision, in time order: step, case, person, day, amount, label."""
    world = world_of(name)
    rows = await pool.fetch(
        """select id, case_id, subject_id, occurred_at, outcome from steps
           where world = $1 and outcome is not null order by occurred_at, id""",
        name,
    )
    return [
        [r["id"], r["case_id"], r["subject_id"], r["occurred_at"].strftime("%Y-%m-%d"), world.amount(r["outcome"]),
         world.label(r["outcome"])]
        for r in rows
    ]  # fmt: skip


@app.get("/api/worlds/{name}/sources")
async def sources(name: str, pool: Pool) -> list[dict[str, Any]]:
    world_of(name)
    rows = await pool.fetch(
        """select s.id, s.version, s.kind, s.title, s.body,
                  (select count(*) from reads r where r.world = s.world and r.kind = 'source' and r.ref_id = s.id
                     and r.ref_version = s.version) as readers
           from sources s where s.world = $1 and s.kind = any($2) order by s.kind desc, s.id, s.version""",
        name, list(EDITABLE[name]),
    )  # fmt: skip
    return [dict(r) for r in rows]


class NewRecall(BaseModel):
    world: str
    preset: str | None = None  # one of the ready-made corrections, on everybody
    source_id: str | None = None  # or the visitor's own edit, on a random group of people
    version: int = 1
    body: str | None = Field(default=None, max_length=MAX_BODY)
    people: int = Field(default=DEFAULT_PEOPLE, ge=5, le=MAX_PEOPLE)
    crash: bool = False  # kill the worker halfway, to show what happens then


async def _own_edit(pool: asyncpg.Pool, ask: NewRecall) -> tuple[str, dict[str, Any], list[str]]:
    row = await pool.fetchrow(
        "select title, kind, body, params from sources where world = $1 and id = $2 and version = $3",
        ask.world, ask.source_id, ask.version,
    )  # fmt: skip
    if row is None or row["kind"] not in EDITABLE[ask.world]:
        raise HTTPException(404, "That source cannot be edited")
    body = (ask.body or "").strip()
    if not body or body == row["body"]:
        raise HTTPException(422, "Change the text first")
    correction = {
        "edits": [{"source_id": ask.source_id, "version": ask.version, "body": body, "params": row["params"]}]
    }
    people = await ledger.people_who_read(pool, ask.world, str(ask.source_id), ask.version, ask.people)
    return f"Your edit: {row['title']}", correction, people


@app.post("/api/recalls", dependencies=[Depends(limit("recall", 12, 600))])
async def start(ask: NewRecall, request: Request, pool: Pool) -> dict[str, str]:
    world_of(ask.world)
    subjects = None
    if ask.preset:
        c = CORRECTIONS[ask.world].get(ask.preset)
        if c is None:
            raise HTTPException(404, "Unknown correction")
        title, correction = c["title"], await preset(pool, ask.world, c)
    else:
        title, correction, subjects = await _own_edit(pool, ask)
        own_edits(visitor(request))
    if await pool.fetchval("select count(*) from recalls where status in ('queued', 'running')") >= 30:
        raise HTTPException(503, "Many recalls are waiting. Please try again in a minute.")
    recall_id = uuid.uuid4().hex[:12]
    await pool.execute(
        "insert into recalls(id, world, title, correction, subjects, crash) values ($1,$2,$3,$4,$5,$6)",
        recall_id, ask.world, title, correction, subjects, ask.crash,
    )  # fmt: skip
    return {"id": recall_id}


async def preset(pool: Any, world: str, c: dict[str, Any]) -> dict[str, Any]:
    """A ready-made correction as full source texts."""
    edits = []
    for source_id, version, find, replace in c["edits"]:
        row = await pool.fetchrow(
            "select body, params from sources where world = $1 and id = $2 and version = $3", world, source_id, version
        )
        if row is None or row["body"].count(find) != 1:
            raise ValueError(f"the correction of {source_id} does not fit the ledger")
        body = row["body"].replace(find, replace)
        edits.append({"source_id": source_id, "version": version, "body": body, "params": row["params"]})
    return {"edits": edits}


async def recall_of(pool: asyncpg.Pool, recall_id: str) -> asyncpg.Record:
    row = await pool.fetchrow("select * from recalls where id = $1", recall_id)
    if row is None:
        raise HTTPException(404, "Unknown recall")
    return row


@app.get("/api/recalls/{recall_id}")
async def progress(recall_id: str, pool: Pool, after: int = 0) -> dict[str, Any]:
    """The state of a recall and every event since the last one the caller saw."""
    row = await recall_of(pool, recall_id)
    events = await pool.fetch(
        "select seq, kind, data, at from recall_events where recall_id = $1 and seq > $2 order by seq limit 500",
        recall_id, after,
    )  # fmt: skip
    ahead = 0
    if row["status"] == "queued":
        ahead = await pool.fetchval(
            "select count(*) from recalls where status in ('queued', 'running') and created_at < $1", row["created_at"]
        )
    source = await briefs.first_edit(pool, row)
    return {
        "id": recall_id, "world": row["world"], "title": row["title"], "status": row["status"], "stats": row["stats"],
        "error": row["error"], "attempts": row["attempts"], "ahead": ahead, "asked": row["asked"], "purpose": row["purpose"],
        "people": len(row["subjects"]) if row["subjects"] else None,
        "source": source,
        "events": [{"seq": e["seq"], "kind": e["kind"], **e["data"]} for e in events],
    }  # fmt: skip


@app.get("/api/recalls/{recall_id}/remedies")
async def remedies(recall_id: str, pool: Pool) -> dict[str, Any]:
    row = await recall_of(pool, recall_id)
    rows = await pool.fetch(
        """select r.subject_id, s.name, r.amount, r.grp, r.state, r.detail from remedies r
           join subjects s on s.world = $2 and s.id = r.subject_id where r.recall_id = $1 order by r.subject_id""",
        recall_id, row["world"],
    )  # fmt: skip
    groups: dict[str, dict[str, Any]] = {}
    for r in rows:
        g = groups.setdefault(r["grp"], {"group": r["grp"], "people": [], "total": 0, "states": defaultdict(int)})
        g["people"].append(
            {"id": r["subject_id"], "name": r["name"], "amount": r["amount"], "state": r["state"],
             "cases": [x["case"] for x in r["detail"]["lines"]]}
        )  # fmt: skip
        g["total"] += r["amount"]
        g["states"][r["state"]] += 1
    for g in groups.values():
        g["seal"] = seal((p["id"], p["amount"]) for p in g["people"] if p["state"] == "draft")
    transfers = await pool.fetchrow(
        """select count(*) as paid, coalesce(sum(amount), 0) as amount,
                  count(*) - count(distinct subject_id) as twice,
                  (select coalesce(sum(attempts), 0) from outbox where recall_id = $1) as sent
           from bank_transfers where key like $1 || '/%'""",
        recall_id,
    )
    return {"groups": list(groups.values()), "bank": dict(transfers)}


class Approval(BaseModel):
    group: str
    seal: str
    crash: bool = False


@app.post("/api/recalls/{recall_id}/approve", dependencies=[Depends(limit("approve", 40, 600))])
async def approve(recall_id: str, ask: Approval, pool: Pool) -> dict[str, int]:
    row = await recall_of(pool, recall_id)
    if row["status"] != "review" or row["purpose"] != "visitor":
        raise HTTPException(409, "This recall is not open for approval")
    try:
        return {"approved": await payments.approve(pool, recall_id, ask.group, ask.seal, crash=ask.crash)}
    except payments.Stale:
        raise HTTPException(409, "The list changed since you looked at it. Please check it again.") from None


@app.post("/api/recalls/{recall_id}/kill", dependencies=[Depends(limit("kill", 10, 600))])
async def kill(recall_id: str, pool: Pool) -> dict[str, bool]:
    """Stop the worker that runs this recall, without letting it clean up."""
    done = await pool.execute(
        "update recalls set killed = true where id = $1 and status = 'running' and purpose = 'visitor'", recall_id
    )
    return {"killed": done.endswith(" 1")}


@app.get("/api/recalls/{recall_id}/people/{subject_id}")
async def person(recall_id: str, subject_id: str, pool: Pool) -> dict[str, Any]:
    """Everything about one person: what was read, what was decided, and what each world says."""
    row = await recall_of(pool, recall_id)
    world = world_of(row["world"])
    name = await pool.fetchval("select name from subjects where world = $1 and id = $2", world.name, subject_id)
    if name is None:
        raise HTTPException(404, "Unknown person")
    rows = await pool.fetch(
        """select s.id, s.case_id, s.agent, s.occurred_at, s.output, s.outcome, r.verdict, r.via, r.wave,
                  r.passed_on as new_passed_on, r.outcome as new_outcome, r.evidence
           from steps s left join recall_steps r on r.recall_id = $1 and r.step_id = s.id
           where s.world = $2 and s.subject_id = $3 order by s.occurred_at, s.id""",
        recall_id, world.name, subject_id,
    )  # fmt: skip
    ids = [r["id"] for r in rows]
    reads = await ledger.reads_of(pool, world.name, ids)
    wanted = await ledger.sources_for(pool, world.name, [x for rs in reads.values() for x in rs])

    steps = []
    for r in rows:
        evidence = r["evidence"] or {}
        shown = {"p": evidence.get("p"), "why": evidence.get("why"), "clear": evidence.get("clear")}
        for side in ("corrected", "control"):
            if side in evidence:
                counts = sorted(evidence[side].items(), key=lambda kv: -kv[1])
                shown[side] = [
                    {"label": _named(world, k), "n": n, "same": k == evidence["recorded"]} for k, n in counts
                ]
        steps.append({
            "id": r["id"], "case": r["case_id"], "agent": r["agent"], "at": r["occurred_at"].isoformat(),
            "output": r["output"], "label": world.label(r["outcome"]) if r["outcome"] else None,
            "new_label": world.label(r["new_outcome"]) if r["new_outcome"] else None,
            "new_passed_on": r["new_passed_on"] if r["verdict"] in ("changed", "carried") else None,
            "verdict": r["verdict"], "via": r["via"], "wave": r["wave"], "evidence": shown,
            "reads": [{"kind": x.kind, "ref": x.ref_id, "slot": x.slot, "version": x.ref_version,
                       "title": wanted[x.ref_id, x.ref_version].title if x.kind == "source" else x.ref_id}
                      for x in reads[r["id"]]],
        })  # fmt: skip
    texts = {s.id: s.body for s in wanted.values() if s.kind in ("message", "flight", "record", "advisory")}
    remedy = await pool.fetchrow(
        "select amount, grp, state, detail from remedies where recall_id = $1 and subject_id = $2",
        recall_id,
        subject_id,
    )
    return {"id": subject_id, "name": name, "steps": steps, "texts": texts, "remedy": dict(remedy) if remedy else None}


@app.get("/api/recalls/{recall_id}/trace/{step_id:path}")
async def trace_of(recall_id: str, step_id: str, pool: Pool) -> dict[str, Any]:
    """What one step read, the exact question in both worlds, and every answer that counted."""
    row = await recall_of(pool, recall_id)
    world = world_of(row["world"])
    found = await trace.of_step(pool, world, row, step_id)
    if found is None:
        raise HTTPException(404, "Unknown step")
    for side in ("original", "corrected"):
        part = found[side] or {"answers": []}
        for a in [*part["answers"], *([part["recorded"]] if "recorded" in part else [])]:
            key = a.pop("key")
            a["label"] = _named(world, key) if key else "The model refused"
    return found


@app.get("/api/recalls/{recall_id}/report.csv")
async def report(recall_id: str, pool: Pool) -> Response:
    """Every decision that the recall checked, with its evidence and what followed from it."""
    row = await recall_of(pool, recall_id)
    world = world_of(row["world"])
    if row["status"] != "review":
        raise HTTPException(409, "This recall is not finished yet")
    rows = await pool.fetch(
        """select s.case_id, u.name, s.occurred_at, s.outcome, r.verdict, r.via, r.outcome as new, r.evidence,
                  m.state, m.amount from recall_steps r
           join steps s on s.world = r.world and s.id = r.step_id
           join subjects u on u.world = s.world and u.id = s.subject_id
           left join remedies m on m.recall_id = r.recall_id and m.subject_id = s.subject_id
           where r.recall_id = $1 and s.outcome is not null order by s.occurred_at, s.id""",
        recall_id,
    )

    def answers(evidence: dict[str, Any], side: str) -> str:
        counts = sorted(evidence.get(side, {}).items(), key=lambda kv: -kv[1])
        return "; ".join(f"{n} x {_named(world, k)}" for k, n in counts)

    out = io.StringIO()
    table = csv.writer(out)
    owed = f"owed to this {world.who[0]} in total ({'US dollars' if world.money else 'cases to reopen'})"
    table.writerow(["case", world.who[0], "decided", "decision", "reached through", "verdict", "corrected decision",
                    "answers with the corrected text", "answers with the original text", "p", "remedy", owed])  # fmt: skip
    for r in rows:
        evidence = r["evidence"] or {}
        amount = (r["amount"] / 100 if world.money else r["amount"]) if r["state"] else ""
        table.writerow([
            r["case_id"], r["name"], r["occurred_at"].strftime("%Y-%m-%d"), world.label(r["outcome"]),
            {"direct": "the wrong document", "knock_on": "an earlier decision"}[r["via"]], r["verdict"],
            world.label(r["new"]) if r["new"] else "", answers(evidence, "corrected"), answers(evidence, "control"),
            f"{evidence['p']:.4f}" if evidence.get("p") is not None else "", r["state"] or "none", amount,
        ])  # fmt: skip
    name = {"content-disposition": f'attachment; filename="recall-{recall_id}.csv"'}
    return Response(out.getvalue(), media_type="text/csv; charset=utf-8", headers=name)


@app.get("/api/recalls/{recall_id}/training.jsonl", dependencies=[Depends(limit("training", 20, 600))])
async def training_rows(recall_id: str, pool: Pool) -> Response:
    """What went wrong and what is right instead, as rows for fine-tuning. Made for Adaption's Adaptive Data."""
    row = await recall_of(pool, recall_id)
    if row["status"] != "review":
        raise HTTPException(409, "This recall is not finished yet")
    rows = await training.as_jsonl(pool, world_of(row["world"]), row)
    name = {"content-disposition": f'attachment; filename="training-{recall_id}.jsonl"'}
    return Response(rows, media_type="application/x-ndjson", headers=name)


def _named(world: Any, key: str) -> str:
    value = json.loads(key)
    return world.label(value) if isinstance(value, dict) and _is_outcome(world, value) else briefs.short(value)


def _is_outcome(world: Any, value: dict[str, Any]) -> bool:
    try:
        world.label(value)
        return True
    except (KeyError, TypeError):
        return False


# Amends' own agents -----------------------------------------------------------------------------------


@asynccontextmanager
async def answered():
    """What a visitor reads when a question to an agent has no answer."""
    try:
        yield
    except helpers.Rejected as error:
        raise HTTPException(422, str(error)) from None
    except BudgetSpent:
        raise HTTPException(503, "Today's model budget is used up. Recorded results still work.") from None
    except NoKey:
        raise HTTPException(503, "This copy has no model key, so it can only show stored answers.") from None
    except (ModelDown, ModelRefused):
        raise HTTPException(503, "The model is not answering right now. Please try again.") from None


class Report(BaseModel):
    world: str
    report: str = Field(min_length=12, max_length=600)


@app.post("/api/crews", dependencies=[Depends(limit("crew", 6, 600))])
async def complain(ask: Report, request: Request, pool: Pool) -> dict[str, str]:
    """Say in plain words what went wrong. The recall crew takes it from there and stops at a person's decision."""
    world = world_of(ask.world)
    own_edits(visitor(request))
    if await pool.fetchval("select count(*) from crews where status in ('queued', 'working')") >= 20:
        raise HTTPException(503, "All crews are busy. Please try again in a minute.")
    return {"id": await crew.report(pool, world, ask.report)}


@app.get("/api/crews")
async def crews(pool: Pool) -> list[dict[str, Any]]:
    """Runs that were kept to be read again, newest first."""
    rows = await pool.fetch(
        """select distinct on (world, report) id, world, report, status, recall_id, created_at, finished_at from crews
           where purpose = 'showcase' and status in ('ready', 'declined') order by world, report, created_at desc"""
    )
    return [
        {
            **{k: r[k] for k in ("id", "world", "report", "status", "recall_id")},
            "at": r["created_at"].isoformat(),
            "seconds": round((r["finished_at"] - r["created_at"]).total_seconds()),
        }
        for r in rows
    ]


async def crew_of(pool: asyncpg.Pool, crew_id: str) -> asyncpg.Record:
    row = await pool.fetchrow("select * from crews where id = $1", crew_id)
    if row is None:
        raise HTTPException(404, "Unknown crew")
    return row


@app.get("/api/crews/{crew_id}")
async def crew_progress(crew_id: str, pool: Pool, after: int = 0) -> dict[str, Any]:
    """The state of a crew and every line of its log since the last one the caller saw."""
    row = await crew_of(pool, crew_id)
    log = await pool.fetch(
        "select * from crew_log where crew_id = $1 and seq > $2 order by seq limit 200", crew_id, after
    )
    return {
        **{k: row[k] for k in ("id", "world", "purpose", "report", "status", "recall_id", "error", "attempts")},
        "at": row["created_at"].isoformat(),
        "log": [
            {**{k: r[k] for k in ("seq", "key", "agent", "kind", "say", "data", "worker")}, "at": r["at"].isoformat()}
            for r in log
        ],
    }


@app.get("/api/crews/{crew_id}/question/{key:path}")
async def crew_question(crew_id: str, key: str, pool: Pool) -> dict[str, Any]:
    """The exact question behind one line of the log."""
    row = await pool.fetchrow(
        """select q.model, q.effort, q.system, q."user" from crew_log l join requests q on q.hash = l.data->>'question'
           where l.crew_id = $1 and l.key = $2""",
        crew_id, key,
    )  # fmt: skip
    if row is None:
        raise HTTPException(404, "No question belongs to this line")
    return dict(row)


@app.post("/api/crews/{crew_id}/kill", dependencies=[Depends(limit("kill", 10, 600))])
async def kill_crew(crew_id: str, pool: Pool) -> dict[str, bool]:
    """Stop the worker of this crew, without letting it clean up."""
    done = await pool.execute(
        "update crews set killed = true where id = $1 and status = 'working' and purpose = 'visitor'", crew_id
    )
    return {"killed": done.endswith(" 1")}


@app.get("/api/recalls/{recall_id}/letters/{group}", dependencies=[Depends(limit("letter", 40, 600))])
async def letter(recall_id: str, group: str, request: Request, pool: Pool) -> dict[str, Any]:
    """Correspondent and Proofreader: one letter for the group, filled in by code for its first person."""
    row = await recall_of(pool, recall_id)
    if group not in helpers.HOW:
        raise HTTPException(404, "No letters for this group")
    if not await pool.fetchval("select 1 from remedies where recall_id = $1 and grp = $2 limit 1", recall_id, group):
        raise HTTPException(404, "Nobody is in this group")
    model = request.app.state.model
    async with answered():
        template = await briefs.letter(pool, model, model, world_of(row["world"]), row, group, "visitor")
    return {"template": template, "example": await briefs.example(pool, row["world"], recall_id, group, template)}


@app.get("/api/recalls/{recall_id}/examine/{step_id:path}", dependencies=[Depends(limit("examine", 40, 600))])
async def examine(recall_id: str, step_id: str, request: Request, pool: Pool) -> dict[str, Any]:
    """Examiner: why could this decision not be settled?"""
    await recall_of(pool, recall_id)
    async with answered():
        found = await briefs.examine(pool, request.app.state.model, recall_id, step_id, "visitor")
    if found is None:
        raise HTTPException(404, "There is nothing to examine here")
    return found


@app.get("/api/showcase")
async def showcase(pool: Pool) -> list[dict[str, Any]]:
    """Finished recalls that were run in full, with their audits."""
    rows = await pool.fetch(
        """select distinct on (world, title) id, world, title, stats, finished_at from recalls
           where purpose = 'showcase' and status = 'review' order by world, title, finished_at desc"""
    )
    return [{**dict(r), "finished_at": r["finished_at"].isoformat()} for r in rows]


server = connect.build(lambda: app.state.pool, own_edits, config.SITE_URL)
app.router.routes.extend(connect.routes(server))

# Last, so that they never hide an API route.
if config.SITE_URL:

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    async def moved(path: str) -> Response:
        """The website has an address of its own."""
        if path.startswith("api/"):
            raise HTTPException(404)
        return RedirectResponse(config.SITE_URL, 308)

elif SITE.exists():
    app.mount("/", StaticFiles(directory=SITE, html=True))
