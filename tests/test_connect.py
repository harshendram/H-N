"""The crew through the API and through MCP, as a browser and as another agent use it."""

import asyncio
import contextlib
import json

import pytest
import uvicorn
from mcp import Client

from amends import config, crew, worker
from amends.api import app as api
from tests.conftest import SHOP
from tests.test_api import site  # noqa: F401
from tests.test_crew import PROPOSE, REPORT, TRY, Staff


@pytest.fixture
async def staffed(site, pool, monkeypatch):  # noqa: F811
    """The API of test_api, with a crew behind it."""
    monkeypatch.setitem(crew.CORRECTABLE, "shop", ("policy",))
    monkeypatch.setitem(worker.WORLDS, "shop", SHOP)
    job = asyncio.create_task(crew.slot(pool, Staff([[TRY], [PROPOSE]]), "c"))
    yield site
    job.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await job


async def test_a_visitor_follows_the_crew(staffed, pool):
    made = (await staffed.post("/api/crews", json={"world": "shop", "report": REPORT})).json()
    seen, status = [], ""
    for _ in range(300):
        state = (await staffed.get(f"/api/crews/{made['id']}", params={"after": seen[-1]["seq"] if seen else 0})).json()
        seen, status = seen + state["log"], state["status"]
        if status in ("ready", "declined", "failed"):
            break
        await asyncio.sleep(0.05)
    assert status == "ready" and state["recall_id"]
    assert len({x["key"] for x in seen}) == len(seen) == await pool.fetchval("select count(*) from crew_log")
    asked = (await staffed.get(f"/api/crews/{made['id']}/question/investigate/1/1")).json()
    assert REPORT in asked["user"] and asked["model"] == config.LARGE
    assert (await staffed.get(f"/api/crews/{made['id']}/question/done")).status_code == 404
    # A visitor's run is not listed for others.
    assert (await staffed.get("/api/crews")).json() == []

    rows = (await staffed.get(f"/api/recalls/{state['recall_id']}/training.jsonl")).text.splitlines()
    assert rows and all(json.loads(r)["completion"] for r in rows)


async def test_nobody_reports_nonsense_or_without_end(staffed):
    async def send(**body):
        return (await staffed.post("/api/crews", json={"world": "shop", "report": REPORT, **body})).status_code

    assert await send(report="bad") == 422 and await send(report="x" * 601) == 422 and await send(world="moon") == 404
    assert [await send() for _ in range(4)][-1] == 429  # six calls in ten minutes, and three are used


async def test_another_agent_reports_a_mistake_but_cannot_approve(staffed, pool):
    api.server._lowlevel_server._session_manager = None  # it runs once, and every test has its own loop
    api.app.router.routes[:] = [r for r in api.app.router.routes if getattr(r, "path", "") != "/mcp"]
    api.app.router.routes[0:0] = api.connect.routes(api.server)
    http = uvicorn.Server(uvicorn.Config(api.app, port=0, lifespan="off", log_level="warning"))
    async with api.server.session_manager.run():
        serving = asyncio.create_task(http.serve())
        while not http.started:
            await asyncio.sleep(0.02)
        port = http.servers[0].sockets[0].getsockname()[1]
        async with Client(f"http://127.0.0.1:{port}/mcp") as agent:
            names = {t.name: t for t in (await agent.list_tools()).tools}
            assert set(names) == {"search_documents", "open_case", "report_mistake", "follow_crew", "read_recall"}
            assert [n for n, t in names.items() if not t.annotations.read_only_hint] == ["report_mistake"]

            async def call(tool, **args):
                return await agent.call_tool(tool, args)

            assert "p01" in (await call("open_case", team="shop", reference="p01")).content[0].text
            assert (await call("open_case", team="shop", reference="nobody")).is_error
            assert (await call("search_documents", team="moon", words="red")).is_error
            made = (await call("report_mistake", team="shop", what_went_wrong=REPORT)).structured_content
            for _ in range(300):
                state = (await call("follow_crew", crew_id=made["crew"])).structured_content
                if state["status"] == "ready":
                    break
                await asyncio.sleep(0.05)
            found = (await call("read_recall", recall_id=state["recall"])).structured_content
            assert found["people_owed"] > 0 and "Only a person" in found["note"]
        http.should_exit = True
        await serving
    assert not await pool.fetchval("select count(*) from outbox")
