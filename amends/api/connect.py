"""Amends as an MCP server, so that other agents can use it: https://modelcontextprotocol.io

An agent that finds a wrong answer can report it here and read what the recall found. It can never approve anything:
there is no tool for it, and the descriptions say who has to decide.
"""

from collections.abc import Callable
from typing import Annotated, Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field

from amends import crew, tools
from amends.agents.helpers import Rejected
from worlds.registry import WORLDS

READS = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
STARTS = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)

Team = Annotated[
    str, Field(description="Whose decisions: " + ", ".join(f"{w.name} ({w.title})" for w in WORLDS.values()))
]


def _world(team: str) -> Any:
    if team not in WORLDS:
        raise ToolError(f"There is no team called {team}. Use one of: {', '.join(WORLDS)}.")
    return WORLDS[team]


def build(pool_of: Callable[[], Any], allow: Callable[[str], None], site: str) -> MCPServer:
    """`allow` raises if this visitor has used up what one visitor may start."""
    server = MCPServer(
        "amends",
        title="Amends",
        version="1.0.0",
        website_url=site or None,
        instructions=(
            "Amends is product recall for AI decisions. If agents decided with a wrong document, report it here in plain "
            "words. A crew of agents finds the wrong sentence, tests the correction and replays every decision that "
            "depended on it. Payments and corrections are always approved by a person on the website, never through "
            "this server. All people and payments are demo data."
        ),
        log_level="WARNING",
    )

    @server.tool(annotations=READS)
    async def search_documents(team: Team, words: Annotated[str, Field(max_length=200)]) -> str:
        """Search the policies, bulletins and advisories that a team of agents decided with."""
        return (await tools.search_documents(pool_of(), _world(team), {"words": words})).text

    @server.tool(annotations=READS)
    async def open_case(team: Team, reference: Annotated[str, Field(max_length=80)]) -> str:
        """Open everything about one case or person: what they asked for, what each agent read, and what it decided."""
        try:
            return (await tools.open_case(pool_of(), _world(team), {"reference": reference})).text[:20_000]
        except Rejected as error:
            raise ToolError(str(error)) from None

    @server.tool(annotations=STARTS)
    async def report_mistake(
        team: Team, what_went_wrong: Annotated[str, Field(min_length=12, max_length=600)], ctx: Context
    ) -> dict[str, Any]:
        """Report a decision or a document that looks wrong. Starts the recall crew, which needs about a minute.

        The crew stops when a person has to decide. It never pays, sends or changes anything. Use follow_crew to read on.
        """
        world = _world(team)
        try:
            allow((ctx.headers or {}).get("x-visitor", "mcp"))
        except Exception as error:
            raise ToolError(str(getattr(error, "detail", "Please try again later."))) from None
        crew_id = await crew.report(pool_of(), world, what_went_wrong)
        return {"crew": crew_id, "next": "Call follow_crew with this id."}

    @server.tool(annotations=READS)
    async def follow_crew(crew_id: str) -> dict[str, Any]:
        """Read what the crew has done so far, who did it, and the result if there is one."""
        pool = pool_of()
        row = await pool.fetchrow("select status, recall_id, error from crews where id = $1", crew_id)
        if row is None:
            raise ToolError("There is no crew with this id.")
        log = await pool.fetch("select agent, say from crew_log where crew_id = $1 and say <> '' order by seq", crew_id)
        return {
            "status": row["status"], "recall": row["recall_id"], "error": row["error"],
            "log": [f"{r['agent']}: {r['say']}" for r in log],
        }  # fmt: skip

    @server.tool(annotations=READS)
    async def read_recall(recall_id: str) -> dict[str, Any]:
        """Read what a recall found: how many decisions were checked, how many change, and what is owed to whom."""
        pool = pool_of()
        row = await pool.fetchrow("select world, title, status, stats from recalls where id = $1", recall_id)
        if row is None:
            raise ToolError("There is no recall with this id.")
        world, s = WORLDS[row["world"]], row["stats"]
        found: dict[str, Any] = {"title": row["title"], "status": row["status"]}
        if row["status"] != "review":
            return found
        owed = f"${s['owed'] / 100:,.2f}" if world.money else f"{s['owed']} reopened cases"
        return found | {
            "decisions_checked": s["reached_decisions"], "verdicts": s["verdicts"], "people_owed": s["people_owed"],
            "owed": owed, "waits_for_a_person": s["needs_person"],
            "approve_at": site or "the website", "note": "Only a person can approve this. No tool here can.",
        }  # fmt: skip

    return server


def routes(server: MCPServer) -> list[Any]:
    """One address, no sessions: any copy of the API can answer any call."""
    # The check of the Host header protects servers on a laptop. This one is public and holds no login.
    safe = TransportSecuritySettings(enable_dns_rebinding_protection=False)
    return server.streamable_http_app(
        stateless_http=True, json_response=True, max_request_body_size=64_000, transport_security=safe
    ).routes
