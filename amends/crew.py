"""The recall crew: from one complaint to the point where a person has to decide.

    Investigator -> code checks the proposal -> recall engine -> Challenger ─┐
         ↑ tools ↓                                               Examiner   ├-> a person
                                                Correspondent <-> Proofreader ┘

Agents decide what to look at, what to doubt and what to write. Code decides who works when, what counts as proof and
when to stop. No agent has a tool that pays, approves or changes a record, so no text can talk one into it.

Every finished piece of work is one line in `crew_log`, under a key that depends only on the work. If a worker dies,
another one reads the log, skips what is done and goes on. While the engine runs, the crew holds no worker at all.
"""

import asyncio
import contextlib
import uuid
from collections.abc import Callable
from typing import Any

import asyncpg

from amends import briefs, ledger, tools
from amends.agents import helpers
from amends.agents.helpers import Rejected
from amends.canonical import digest, stable
from amends.recall import audit
from amends.recall.engine import Correction, Settled
from amends.recall.replay import Sampler
from amends.runtime.budget import BudgetSpent, price
from amends.runtime.model import Answer, Model, ModelDown, ModelRefused, NoKey
from amends.world import Request, World
from worlds.registry import CORRECTABLE, WORLDS

LEASE = 12.0
TURNS = 10  # of the Investigator
PEOPLE = 15  # a correction that nobody has recalled before is tried on this many
DOUBTS, SHOWN, UNCLEAR = 3, 60, 3  # picks of the Challenger, decisions it sees, cases for the Examiner
REVIEWERS = ("challenger", "proofreader")
_WHY = {BudgetSpent: "budget", NoKey: "no_key", ModelDown: "provider", ModelRefused: "refused"}


class Killed(Exception):
    """The worker was stopped, or another one has taken over."""


def why(error: BaseException) -> str | None:
    return next((text for kind, text in _WHY.items() if isinstance(error, kind)), None)


class Run:
    """One worker's hold on one crew."""

    def __init__(
        self, pool: asyncpg.Pool, model: Model, row: asyncpg.Record, worker: str, reviewer: Model | None = None
    ) -> None:
        self.pool, self.real, self.row, self.worker = pool, model, row, worker
        self.reviewer = reviewer or model  # checks what the others did, if possible with a model of another family
        self.id, self.world, self.purpose = row["id"], WORLDS[row["world"]], row["purpose"]
        self.log: dict[str, dict[str, Any]] = {}

    async def load(self) -> None:
        rows = await self.pool.fetch("select key, data from crew_log where crew_id = $1", self.id)
        self.log = {r["key"]: r["data"] for r in rows}

    async def note(
        self, key: str, agent: str, kind: str, say: str, data: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Write one line. If a line with this key exists, that one counts, so nothing ever happens twice."""
        if key in self.log:
            return self.log[key]
        done = await self.pool.fetchval(
            """insert into crew_log(crew_id, key, agent, kind, say, data, worker)
               select $1, $2, $3, $4, $5, $6, $7 where exists (select 1 from crews where id = $1 and worker = $7)
               on conflict (crew_id, key) do nothing returning data""",
            self.id, key, agent, kind, say, data or {}, self.worker,
        )  # fmt: skip
        if done is None:
            done = await self.pool.fetchval("select data from crew_log where crew_id = $1 and key = $2", self.id, key)
            if done is None:  # this worker no longer owns the crew
                raise Killed
        self.log[key] = done
        return done

    def model(self, agent: str, key: str, say: Callable[[dict[str, Any]], str]) -> Model:
        real = self.reviewer if agent in REVIEWERS else self.real
        return _Noted(self, real, agent, key, say)

    def sampler(self) -> Sampler:
        return Sampler(self.pool, self.real, purpose=self.purpose)


class _Noted:
    """The model, with a memory. An answer that is in the log is not asked for again."""

    def __init__(self, run: Run, real: Model, agent: str, key: str, say: Callable[[dict[str, Any]], str]) -> None:
        self.run, self.real, self.agent, self.key, self.say, self.count = run, real, agent, key, say, 0

    async def answer(self, request: Request, *, purpose: str) -> Answer:
        self.count += 1
        key = f"{self.key}/{self.count}"
        data = self.run.log.get(key)
        if data is None:
            a = await self.real.answer(request, purpose=purpose)
            by = a.by or request.model
            data = {
                "output": a.output, "model": by, "tokens": [a.tokens_in, a.tokens_out], "ms": a.latency_ms,
                "usd": round(price(by, a.tokens_in, a.tokens_out), 5),
                "question": await ledger.save_request(self.run.pool, request),
            }  # fmt: skip
            data = await self.run.note(key, self.agent, "think", self.say(a.output)[:400], data)
        return Answer(data["output"], *data["tokens"], data["ms"])


# The Investigator and its tools ---------------------------------------------------------------------


def _told(action: dict[str, Any], ok: bool, shown: dict[str, Any], text: str) -> str:
    """One line for people about what a tool did. Written by code, so it is always what really happened."""
    tool = action["tool"]
    if not ok:
        return text
    if tool == "search_documents":
        return f"Searched all documents for “{action['words'][:80]}”: {len(shown['found'])} found"
    if tool == "read_document":
        return f"Read {shown['title']}"
    if tool == "open_case":
        return f"Opened the file of {shown['name']}"
    if tool == "find_cases":
        n = shown["used"]
        return f"Found {n} {'case that was' if n == 1 else 'cases that were'} decided with this document"
    if tool == "try_edit":
        now = [r for r in shown["rows"] if r["verdict"] == "changed"]
        if now:
            r = now[0]
            return f"Replayed {shown['name']}: {r['was']} becomes {r['now']} in {r['agree']} of {r['answers']} answers"
        return f"Replayed {shown['name']}: no result changes"
    return text


async def _use(run: Run, key: str, action: dict[str, Any]) -> dict[str, Any]:
    """One tool call, with its guard. Its result is stored, so after a crash it is not repeated."""
    if key in run.log:
        return run.log[key]
    kinds, ok = CORRECTABLE[run.world.name], True
    try:
        match action["tool"]:
            case "search_documents":
                r = await tools.search_documents(run.pool, run.world, action)
            case "read_document":
                r = await tools.read_document(run.pool, run.world, action)
            case "open_case":
                r = await tools.open_case(run.pool, run.world, action)
            case "find_cases":
                r = await tools.find_cases(run.pool, run.world, action)
            case "try_edit":
                r = await tools.try_edit(run.pool, run.world, run.sampler(), action, kinds)
            case "propose":
                r = await _propose(run, action, kinds)
            case _:
                r = tools.Result(action["reason"], {})
        text, shown = r.text[:9000], r.shown
    except Rejected as error:
        ok, text, shown = False, str(error), {}
    data = {"tool": action["tool"], "args": action, "ok": ok, "text": text, "shown": shown}
    return await run.note(key, "code" if not ok or action["tool"] == "propose" else "investigator", "tool",
                          _told(action, ok, shown, text), data)  # fmt: skip


async def _propose(run: Run, a: dict[str, Any], kinds: tuple[str, ...]) -> tools.Result:
    """The gate in front of the engine: an exact edit, a reason that somebody wrote down, and a test on a real person."""
    doc = await tools.document(run.pool, run.world, a["id"], a["version"])
    body = helpers.checked_edit(a, doc, kinds, tools.MOST)
    source = run.row["report"] if a["source"] == "report" else None
    if source is None and a["source"] != a["id"]:
        source = await run.pool.fetchval(
            "select body from sources where world = $1 and id = $2 and kind = any($3) order by version desc limit 1",
            run.world.name, a["source"], list(tools.DOCUMENTS),
        )  # fmt: skip
    helpers.checked_quote(a["quote"], source)
    tried = [d["shown"]["body"] for d in run.log.values() if d.get("tool") == "try_edit" and d["ok"]]
    if digest(body) not in tried:
        raise Rejected("This exact edit has not been tried on anybody yet. Use try_edit with it first.")
    edits = tools.correction(doc, body).edits
    shown = {
        "title": doc["title"],
        "body": body,
        "edits": [vars(e) for e in edits],
        "quote": a["quote"],
        "source": a["source"],
    }
    return tools.Result("Checked by code: the edit fits, the quote is real, and it was tested on a person.", shown)


async def investigate(run: Run) -> dict[str, Any] | None:
    """Think, use tools, think again. Returns the accepted proposal, or None if the agent declines."""
    history: list[str] = []
    for turn in range(1, TURNS + 1):
        key = f"investigate/{turn}"
        request = helpers.investigate_request(
            run.world.title, CORRECTABLE[run.world.name], run.row["report"], "\n\n".join(history), TURNS - turn
        )
        thought = (await run.model("investigator", key, lambda o: o["say"]).answer(request, purpose=run.purpose)).output
        wanted = [a for a in thought["actions"] if a["tool"] in helpers.LAST][:1] or thought["actions"][:3]
        results = await asyncio.gather(*(_use(run, f"{key}/tool/{i}", a) for i, a in enumerate(wanted)))
        for r in results:
            if r["ok"] and r["tool"] == "propose":
                return r["shown"] | {"reason": r["args"]["reason"]}
            if r["ok"] and r["tool"] == "decline":
                return None
        parts = [f"TURN {turn}. You said: {thought['say']}"]
        parts += [f"{stable(r['args'])}\n{'' if r['ok'] else 'REFUSED BY CODE: '}{r['text']}" for r in results]
        history.append("\n\n".join(parts if results else [*parts, "You used no tool."]))
    await run.note(
        "investigate/end", "code", "note", f"Stopped after {TURNS} turns without a correction that can be proved."
    )
    return None


async def hand_over(run: Run, found: dict[str, Any]) -> None:
    """Give the correction to the engine and let go. The crew is woken up when the recall is finished."""
    correction = {"edits": found["edits"]}
    (edit,) = found["edits"]
    rows = await run.pool.fetch(
        "select id, title, correction from recalls where world = $1 and purpose = 'showcase' and status = 'review'",
        run.world.name,
    )
    known = next((r for r in rows if r["correction"]["edits"] == correction["edits"]), None)
    subjects, say = (
        None,
        "This exact correction was recalled before and its answers are stored, so everybody is checked.",
    )
    if known is None:
        tried = [d["shown"]["person"] for d in run.log.values() if d.get("tool") == "try_edit" and d["ok"]]
        readers = await ledger.people_who_read(run.pool, run.world.name, edit["source_id"], edit["version"], PEOPLE)
        subjects = list(dict.fromkeys([*tried, *readers]))[:PEOPLE]
        say = (
            f"Nobody has recalled this before. The engine asks new questions about {len(subjects)} {run.world.who[1]}."
        )
    shared = known is not None and run.purpose == "showcase"
    chosen = known["id"] if shared else uuid.uuid4().hex[:12]
    # Written first: as soon as the crew waits, a quick recall can wake it up on another worker.
    recall_id = (
        await run.note("hand/engine", "engine", "hand", say, {"recall": chosen, "everybody": subjects is None})
    )["recall"]
    async with run.pool.acquire() as con, con.transaction():
        if not shared:
            await con.execute(
                """insert into recalls(id, world, purpose, title, correction, subjects) values ($1,$2,$3,$4,$5,$6)
                   on conflict do nothing""",
                recall_id, run.world.name, run.purpose, f"Your report: {found['title']}", correction, subjects,
            )  # fmt: skip
        done = await con.fetchval(
            """update crews set status = 'waiting', correction = $3, recall_id = $4, lease_until = null
               where id = $1 and worker = $2 and status = 'working' returning id""",
            run.id, run.worker, correction, recall_id,
        )  # fmt: skip
        if done is None:
            raise Killed


# After the recall ------------------------------------------------------------------------------------


async def _challenge(run: Run, recall: asyncpg.Record) -> None:
    rows = await run.pool.fetch("select * from recall_steps where recall_id = $1", recall["id"])
    settled = {
        r["step_id"]: Settled(r["step_id"], r["wave"], r["verdict"], r["via"], r["passed_on"], r["outcome"], r["evidence"] or {})
        for r in rows
    }  # fmt: skip
    correction = Correction.of(recall["correction"])

    def say(o: dict[str, Any]) -> str:
        n = len(o["picks"][:DOUBTS])
        return (
            f"I find {n} of the unchanged results hard to believe."
            if n
            else "I looked for a mistake and found no good reason to doubt the result."
        )

    shown, picked, _ = await audit.doubts(
        run.pool, run.model("challenger", "challenge", say), run.world, correction, settled,
        title=recall["title"], seed=recall["id"], purpose=run.purpose, most=DOUBTS, shown=SHOWN,
    )  # fmt: skip
    if not shown:
        await run.note(
            "challenge/none", "challenger", "note", "No result stayed the same, so there is nothing to doubt."
        )
    if picked and "challenge/replay" not in run.log:
        missed = await audit.check(run.pool, run.world, correction, run.sampler(), settled, [p["step"] for p in picked])
        say_ = (
            f"The Challenger was right about {len(missed)} of {len(picked)}. A person has to look at them."
            if missed else f"Replayed all {len(picked)} in full: the recall was right each time."
        )  # fmt: skip
        await run.note("challenge/replay", "engine", "tool", say_, {"picked": picked, "missed": missed, "shown": shown})


async def _examine(run: Run, recall: asyncpg.Record) -> None:
    steps = [
        r["step_id"]
        for r in await run.pool.fetch(
            """select r.step_id from recall_steps r join steps s on s.world = r.world and s.id = r.step_id
               where r.recall_id = $1 and r.verdict = 'unstable' and s.outcome is not null order by r.step_id""",
            recall["id"],
        )
    ]
    if not steps:
        await run.note("examine/none", "examiner", "note", "Every result is clear, so there is nothing to explain.")
        return

    async def one(step: str) -> None:
        case = step.rsplit("/", 1)[0]
        model = run.model("examiner", f"examine/{step}", lambda o: f"Case {case}: {o['why']}")
        found = await briefs.examine(run.pool, model, recall["id"], step, run.purpose)
        if found:  # explained before, for somebody else: the stored answer is shown
            await run.note(
                f"examine/{step}/1",
                "examiner",
                "note",
                f"Case {case}: {found['why']}",
                {"output": found, "stored": True},
            )

    await asyncio.gather(*(one(s) for s in steps[:UNCLEAR]))
    if len(steps) > UNCLEAR:
        await run.note(
            "examine/rest",
            "examiner",
            "note",
            f"{len(steps) - UNCLEAR} more are unclear. I explain each one when you open it.",
        )


async def _write(run: Run, recall: asyncpg.Record) -> None:
    rows = await run.pool.fetch(
        "select distinct grp from remedies where recall_id = $1 and state = 'draft' order by grp", recall["id"]
    )
    groups = [r["grp"] for r in rows if r["grp"] in helpers.HOW]
    if not groups or not run.world.money:
        await run.note(
            "letter/none",
            "correspondent",
            "note",
            "There is nobody to write to." if not groups else "Reopened cases need no letter.",
        )
        return

    def drafted(o: dict[str, Any]) -> str:
        try:
            helpers.checked_letter(o)
        except Rejected as error:
            return f"Code refused this draft: {error}."
        return f"Letter: “{o['subject']}”"

    async def one(group: str) -> None:
        drafts = f"letter/{group}/draft/"

        def read(o: dict[str, Any]) -> str:
            last = max((k for k in run.log if k.startswith(drafts)), key=lambda k: int(k.rsplit("/", 1)[1]))
            found = helpers.real_problems(o, run.log[last]["output"])
            return f"Sent back: {found[0]['why']}" if found else "This letter says only what the facts support."

        writer = run.model("correspondent", drafts.rstrip("/"), drafted)
        reader = run.model("proofreader", f"letter/{group}/read", read)
        letter = await briefs.letter(run.pool, writer, reader, run.world, recall, group, run.purpose)
        if f"{drafts}1" not in run.log:  # written before, for somebody else
            await run.note(
                f"letter/{group}/draft/1",
                "correspondent",
                "note",
                f"Letter: “{letter['subject']}”",
                {"output": letter, "stored": True},
            )

    await asyncio.gather(*(one(g) for g in groups))


async def finish(run: Run) -> None:
    """Three agents at the same time. If one fails, the others and the result still count."""
    recall = await run.pool.fetchrow("select * from recalls where id = $1", run.row["recall_id"])
    if recall["status"] == "failed":
        return await close(run, "failed", recall["error"])
    s = recall["stats"]
    changed = s["verdicts"].get("changed", 0)
    await run.note(
        "engine/result",
        "engine",
        "hand",
        f"Checked {s['reached_decisions']} decisions: {changed} would have been different.",
        s,
    )

    async def guarded(agent: str, work: Any) -> None:
        try:
            await work(run, recall)
        except (BudgetSpent, ModelDown, ModelRefused, Rejected) as error:
            await run.note(
                f"{agent}/failed",
                agent,
                "note",
                "I could not finish. The result above does not depend on me.",
                {"error": why(error) or str(error)},
            )

    await asyncio.gather(
        guarded("challenger", _challenge), guarded("examiner", _examine), guarded("correspondent", _write)
    )
    who, worth = s["people_owed"], f"${s['owed'] / 100:,.2f}" if run.world.money else f"{s['owed']} reopened cases"
    say = (
        f"{who} {run.world.who[who != 1]} should get {worth}. Nothing has moved: this needs your stamp."
        if who else "Nobody is owed anything, so there is nothing to approve."
    )  # fmt: skip
    await run.note("done", "code", "hand", say, {"people": who, "owed": s["owed"], "unclear": s["needs_person"]})
    await close(run, "ready")


async def close(run: Run, status: str, error: str | None = None) -> None:
    await run.pool.execute(
        """update crews set status = $3, error = $4, finished_at = now(), lease_until = null
           where id = $1 and worker = $2 and status = 'working'""",
        run.id, run.worker, status, error,
    )  # fmt: skip


async def work(run: Run) -> None:
    await run.load()
    if run.row["recall_id"]:
        return await finish(run)
    found = await investigate(run)
    if found is None:
        return await close(run, "declined")
    await hand_over(run, found)


# In the worker ---------------------------------------------------------------------------------------


async def claim(pool: asyncpg.Pool, worker: str) -> asyncpg.Record | None:
    """The next crew with something to do: a new one, one whose recall is finished, or one whose worker has died."""
    return await pool.fetchrow(
        """with next as (
             select id, status as was from crews c
             where status = 'queued' or (status = 'working' and lease_until < now())
                or (status = 'waiting' and exists (select 1 from recalls r where r.id = c.recall_id and r.status in ('review', 'failed')))
             order by (purpose <> 'visitor'), created_at limit 1 for update skip locked)
           update crews c set status = 'working', worker = $1, killed = false, attempts = attempts + (next.was = 'working')::int,
                              lease_until = now() + make_interval(secs => $2)
           from next where c.id = next.id returning c.*, next.was""",
        worker, LEASE,
    )  # fmt: skip


async def _hold(run: Run) -> None:
    while True:
        await asyncio.sleep(LEASE / 8)
        row = await run.pool.fetchrow(
            """update crews set lease_until = case when killed then lease_until else now() + make_interval(secs => $3) end
               where id = $1 and worker = $2 and status = 'working' returning killed""",
            run.id, run.worker, LEASE,
        )  # fmt: skip
        if row is not None and row["killed"]:
            raise Killed


async def handle(
    pool: asyncpg.Pool, model: Model, row: asyncpg.Record, worker: str, reviewer: Model | None = None
) -> None:
    run = Run(pool, model, row, worker, reviewer)
    if row["was"] == "working":
        await run.note(
            f"took-over/{row['attempts']}",
            "code",
            "note",
            "Another worker took over. It read the log and goes on where the first one stopped.",
        )
    job, hold = asyncio.create_task(work(run)), asyncio.create_task(_hold(run))
    done, _ = await asyncio.wait({job, hold}, return_when=asyncio.FIRST_COMPLETED)
    for task in {job, hold} - done:
        task.cancel()
        await asyncio.wait({task})  # not `await task`: that would also swallow a stop signal for this slot
    error = next(iter(done)).exception()
    if error is None:
        return
    if isinstance(error, Killed):
        # No clean-up on purpose: the lease has to run out, as after a real crash.
        with contextlib.suppress(Killed):
            await run.note(
                f"died/{row['attempts']}",
                "code",
                "worker_died",
                "The worker of this crew was stopped. Its claim runs out in a few seconds.",
            )
        return
    if (known := why(error)) or row["attempts"] >= 3:
        await close(run, "failed", known or "internal")
    else:
        await pool.execute("update crews set lease_until = now() where id = $1 and worker = $2", row["id"], worker)
    if known not in ("budget", "no_key"):
        print(stable({"crew": row["id"], "error": type(error).__name__, "text": str(error)[:300]}), flush=True)


async def slot(pool: asyncpg.Pool, model: Model, name: str, reviewer: Model | None = None) -> None:
    while True:
        try:
            row = await claim(pool, name)
            if row is None:
                await asyncio.sleep(0.5)
                continue
            await handle(pool, model, row, name, reviewer)
        except (asyncpg.PostgresError, asyncpg.InterfaceError, OSError) as error:
            print(stable({"slot": name, "error": type(error).__name__}), flush=True)
            await asyncio.sleep(2)


async def report(pool: asyncpg.Pool, world: World, text: str, purpose: str = "visitor") -> str:
    """Somebody complains. A crew takes it from here."""
    crew_id = uuid.uuid4().hex[:12] if purpose == "visitor" else f"{world.name}-{digest([text, uuid.uuid4().hex])[:6]}"
    await pool.execute(
        "insert into crews(id, world, purpose, report) values ($1,$2,$3,$4)", crew_id, world.name, purpose, text.strip()
    )
    return crew_id
