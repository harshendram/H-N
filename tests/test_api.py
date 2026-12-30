import asyncio
import contextlib
import os
import subprocess
import sys
from collections import Counter

import httpx
import pytest

from amends import worker
from amends.api import app as api
from amends.recall import payments
from tests.conftest import FIXED, RULE, SHOP, ShopModel, fill_shop


@pytest.fixture
async def site(pool, monkeypatch):
    """The real API on a shop database, with one real worker behind it."""
    monkeypatch.setitem(api.WORLDS, "shop", SHOP)
    monkeypatch.setitem(api.EDITABLE, "shop", ("policy",))
    monkeypatch.setitem(
        api.CORRECTIONS,
        "shop",
        {"blue": {"title": "Blue was left out", "story": "", "edits": [("rule", 1, RULE, FIXED)]}},
    )
    api._seen.clear()
    api.app.state.pool, api.app.state.model = pool, ShopModel()
    await fill_shop(pool, ShopModel())
    jobs = [asyncio.create_task(worker.slot(pool, ShopModel(), "w")), asyncio.create_task(worker.pay(pool, "p"))]
    transport = httpx.ASGITransport(app=api.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    for job in jobs:
        job.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await job


async def finish(site, recall_id):
    for _ in range(300):
        state = (await site.get(f"/api/recalls/{recall_id}")).json()
        if state["status"] in ("review", "failed"):
            return state
        await asyncio.sleep(0.05)
    raise AssertionError(state)


async def test_the_whole_visitor_path(site, pool):
    made = (await site.post("/api/recalls", json={"world": "shop", "preset": "blue"})).json()
    state = await finish(site, made["id"])
    assert state["status"] == "review" and state["stats"]["knock_on"] == 10
    assert state["source"]["before"] == RULE and state["source"]["after"] == FIXED

    remedies = (await site.get(f"/api/recalls/{made['id']}/remedies")).json()
    (group,) = remedies["groups"]
    assert (group["group"], len(group["people"]), group["total"]) == ("both", 10, 10 * 1000)

    lines = (await site.get(f"/api/recalls/{made['id']}/report.csv")).text.splitlines()
    assert len(lines) == 1 + state["stats"]["reached_decisions"]
    (first,) = (x for x in lines if x.startswith("p01a,"))
    assert "$50,the wrong document,changed,$10,8 x $10,8 x $50," in first and first.endswith("draft,10.0")

    person = (await site.get(f"/api/recalls/{made['id']}/people/p01")).json()
    second = next(s for s in person["steps"] if s["id"] == "p01b/judge")
    assert (second["via"], second["label"], second["new_label"]) == ("knock_on", "$0", "$50")
    assert second["evidence"]["corrected"][0] == {"label": "$50", "n": 5, "same": False}

    stale = await site.post(f"/api/recalls/{made['id']}/approve", json={"group": "both", "seal": "0" * 64})
    assert stale.status_code == 409
    fine = await site.post(f"/api/recalls/{made['id']}/approve", json={"group": "both", "seal": group["seal"]})
    assert fine.json() == {"approved": 10}
    again = await site.post(f"/api/recalls/{made['id']}/approve", json={"group": "both", "seal": group["seal"]})
    assert again.status_code == 409
    for _ in range(100):
        bank = (await site.get(f"/api/recalls/{made['id']}/remedies")).json()["bank"]
        if bank["paid"] == 10:
            break
        await asyncio.sleep(0.05)
    assert (bank["paid"], bank["amount"], bank["twice"]) == (10, 10_000, 0)


async def test_crashes_on_request_change_nothing_for_the_people(site, monkeypatch):
    monkeypatch.setattr(worker, "LEASE", 1.0)
    monkeypatch.setattr(payments, "LEASE", 0.5)
    made = (await site.post("/api/recalls", json={"world": "shop", "preset": "blue", "crash": True})).json()
    state = await finish(site, made["id"])
    assert state["attempts"] == 2 and state["stats"]["knock_on"] == 10
    (group,) = (await site.get(f"/api/recalls/{made['id']}/remedies")).json()["groups"]
    ask = {"group": "both", "seal": group["seal"], "crash": True}
    assert (await site.post(f"/api/recalls/{made['id']}/approve", json=ask)).json() == {"approved": 10}
    for _ in range(200):
        data = (await site.get(f"/api/recalls/{made['id']}/remedies")).json()
        if data["groups"][0]["states"].get("paid") == 10:
            break
        await asyncio.sleep(0.05)
    assert data["bank"] == {"paid": 10, "amount": 10_000, "twice": 0, "sent": 20}


async def test_a_visitors_own_edit_runs_on_a_few_whole_people(site):
    ask = {"world": "shop", "source_id": "rule", "body": FIXED, "people": 6}
    made = (await site.post("/api/recalls", json=ask)).json()
    state = await finish(site, made["id"])
    assert state["people"] == 6 and state["stats"]["reached_people"] == 6


@pytest.mark.parametrize(
    ("ask", "status"),
    [
        ({"world": "nowhere", "preset": "blue"}, 404),
        ({"world": "shop", "preset": "green"}, 404),
        ({"world": "shop", "source_id": "rule", "body": RULE}, 422),  # nothing changed
        ({"world": "shop", "source_id": "rule", "body": "  "}, 422),
        ({"world": "shop", "source_id": "rule", "body": "x" * 4001}, 422),
        ({"world": "shop", "source_id": "claim/p01a", "body": "pay me"}, 404),  # another person's message
        ({"world": "shop", "source_id": "rule", "body": FIXED, "people": 5000}, 422),
    ],
)
async def test_bad_requests_are_refused(site, ask, status):
    assert (await site.post("/api/recalls", json=ask)).status_code == status


async def test_one_address_cannot_flood_the_queue(site):
    me, other = {"x-visitor": "10.0.0.1"}, {"x-visitor": "10.0.0.2"}
    ask = {"world": "shop", "preset": "green"}
    codes = [(await site.post("/api/recalls", json=ask, headers=me)).status_code for _ in range(14)]
    assert codes.count(429) == 2
    assert (await site.post("/api/recalls", json=ask, headers=other)).status_code == 404


async def test_shared_recalls_cannot_be_approved_or_killed(site, pool):
    made = (await site.post("/api/recalls", json={"world": "shop", "preset": "blue"})).json()
    await finish(site, made["id"])
    await pool.execute("update recalls set purpose = 'showcase'")
    seal = (await site.get(f"/api/recalls/{made['id']}/remedies")).json()["groups"][0]["seal"]
    reply = await site.post(f"/api/recalls/{made['id']}/approve", json={"group": "both", "seal": seal})
    assert reply.status_code == 409
    assert (await site.post(f"/api/recalls/{made['id']}/kill")).json() == {"killed": False}


async def test_browsers_may_ask_before_they_post(site):
    assert (await site.options("/api/recalls")).status_code == 204
    assert (await site.options("/api/recalls/abc/approve")).status_code == 204


async def test_answers_carry_safe_headers(site):
    headers = (await site.get("/api/health")).headers
    assert "default-src 'self'" in headers["content-security-policy"] and headers["x-content-type-options"] == "nosniff"


async def test_text_that_cannot_be_stored_gets_a_clear_answer(site):
    ask = {"world": "shop", "source_id": "rule", "body": FIXED + "\x00"}
    replies = [
        await site.post("/api/recalls", json=ask),
        await site.post("/api/recalls", json=ask | {"body": FIXED, "version": 10**12}),
        await site.post("/api/recalls", content=b'{"world":"shop","source_id":"rule","body":"\\ud800"}'),
        await site.get("/api/recalls/a%00b"),
    ]
    assert [r.status_code for r in replies] == [422] * 4


async def test_one_visitor_cannot_use_up_the_day(site):
    for i in range(12):
        made = await site.post("/api/recalls", json={"world": "shop", "source_id": "rule", "body": f"{FIXED} {i}"})
        assert made.status_code == 200, made.text
        api._seen.pop(("recall", "127.0.0.1"), None)  # only the daily limit is tested here
        await finish(site, made.json()["id"])
    last = await site.post("/api/recalls", json={"world": "shop", "source_id": "rule", "body": f"{FIXED} last"})
    assert last.status_code == 429 and "ready-made" in last.json()["detail"]
    assert (await site.post("/api/recalls", json={"world": "shop", "preset": "blue"})).status_code == 200


async def test_errors_are_never_kept_by_the_browser(site):
    """During a deployment, one server may not know the files of the other. The next try must reach the right one."""
    reply = await site.get("/assets/World-of-another-version.js")
    assert reply.status_code == 404
    assert reply.headers["cache-control"] == "no-cache"


async def test_a_trace_shows_the_exact_questions_and_every_answer(site, pool):
    made = (await site.post("/api/recalls", json={"world": "shop", "preset": "blue"})).json()
    await finish(site, made["id"])

    wrong = (await site.get(f"/api/recalls/{made['id']}/trace/p01a/judge")).json()
    assert wrong["matches"] and (wrong["verdict"], wrong["via"]) == ("changed", "direct")
    assert RULE in wrong["original"]["user"] and FIXED in wrong["corrected"]["user"]
    assert [r["changed"] for r in wrong["reads"] if r["ref"] == "rule"] == [True]
    # The trace must tell the same story as the numbers next to the person.
    person = (await site.get(f"/api/recalls/{made['id']}/people/p01")).json()
    for step in person["steps"]:
        t = (await site.get(f"/api/recalls/{made['id']}/trace/{step['id']}")).json()
        shown = {
            "corrected": (t["corrected"] or {}).get("answers", []),
            "control": [t["original"]["recorded"], *t["original"]["answers"]],
        }
        for side in ("corrected", "control"):
            if side in step["evidence"]:
                counted = {x["label"]: x["n"] for x in step["evidence"][side]}
                assert counted == Counter(a["label"] for a in shown[side])
        hashes = await pool.fetchval("select evidence from recall_steps where step_id = $1", step["id"])
        if hashes and "requests" in hashes:
            assert hashes["requests"] == [t["original"]["hash"], t["corrected"]["hash"]]
    assert wrong["corrected"]["answers"][0]["fresh"] and wrong["corrected"]["answers"][0]["tokens"] == [10, 10]

    untouched = (await site.get(f"/api/recalls/{made['id']}/trace/p00a/judge")).json()
    assert untouched["verdict"] in ("unaffected", "same_input")
    assert (await site.get(f"/api/recalls/{made['id']}/trace/nobody/judge")).status_code == 404


async def test_the_system_reports_what_it_is_doing(site, pool):
    made = (await site.post("/api/recalls", json={"world": "shop", "preset": "blue"})).json()
    await finish(site, made["id"])
    beat = asyncio.create_task(worker.beat(pool, "abcd"))
    await asyncio.sleep(0.2)
    beat.cancel()
    api._live["until"] = 0
    now = (await site.get("/api/system")).json()
    assert (now["workers"], now["finished"], now["queued"], now["twice"]) == (1, 1, 0, 0)
    assert now["answers"] == await pool.fetchval("select count(*) from samples")


def test_the_old_address_forwards_to_the_new_site():
    """The API server also had the website once. Links to it must keep working, and /api must not move."""
    code = (
        "import asyncio, httpx\n"
        "from amends.api.app import app\n"
        "async def main():\n"
        "    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url='http://old') as c:\n"
        "        for path in ('/', '/index.html', '/assets/x.js'):\n"
        "            r = await c.get(path); print(r.status_code, r.headers.get('location'))\n"
        "        print((await c.get('/api/nothing')).status_code)\n"
        "asyncio.run(main())"
    )
    done = subprocess.run(
        [sys.executable, "-c", code],
        env=os.environ | {"SITE_URL": "https://new.example/"},
        capture_output=True,
        text=True,
    )
    lines = done.stdout.split("\n")
    assert lines[0] == lines[1] == lines[2] == "308 https://new.example", done.stderr
    assert lines[3] == "404"
