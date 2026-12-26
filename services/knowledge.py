"""Private, stateless MCP service. Only Diagnosis receives this service's capability."""

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from services.common import (
    RECALL_TOOL,
    TOOL,
    Query,
    RecallQuery,
    RecallResults,
    Results,
    trace,
)
from services.evidence import recalls, search
from services.mcp import guarded

server = FastMCP(
    "Knowledge",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        allowed_hosts=["127.0.0.1:*", "knowledge:8792"],
    ),
)


@server.tool(name=TOOL)
async def search_technical_bulletins(vehicle: Query) -> Results:
    """Return candidate bulletins. A missing engine requires clarification."""
    match = await search(vehicle)
    trace(
        "tools/call",
        "candidate" if match else "empty",
        tool=TOOL,
        evidence=match.id if match else None,
    )
    return Results(bulletins=[match] if match else [])


@server.tool(name=RECALL_TOOL)
async def check_vehicle_recalls(vehicle: RecallQuery) -> RecallResults:
    """Return Canadian recalls that list this model and year. Never needs a VIN."""
    found = await recalls(vehicle)
    trace(
        "tools/call",
        "candidate" if found.recalls else "empty",
        tool=RECALL_TOOL,
        evidence=found.recalls[0].id if found.recalls else None,
    )
    return found


app = guarded(server, "KNOWLEDGE_KEY", "vehicle")
