"""Private, stateless MCP service. Only Diagnosis receives this service's capability."""

import json

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse

from services.common import (
    RECALL_TOOL,
    REVISION,
    TOOL,
    Query,
    RecallQuery,
    RecallResults,
    Results,
    authorized,
    trace,
)
from services.evidence import recalls, search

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


transport = server.streamable_http_app()


async def app(scope, receive, send):
    if scope["type"] != "http":
        return await transport(scope, receive, send)
    request = Request(scope, receive)

    async def reject(status):
        return await JSONResponse({"error": "Request rejected"}, status_code=status)(
            scope, receive, send
        )

    if request.url.path != "/mcp" or not authorized(request.headers, "KNOWLEDGE_KEY"):
        return await reject(403)
    if request.method != "POST":
        return await reject(405)
    try:
        body = await request.json()
        method = body["method"]
        version = (
            body["params"]["protocolVersion"]
            if method == "initialize"
            else request.headers.get("mcp-protocol-version")
        )
        if version != REVISION:
            return await reject(400)
        if method == "tools/call":
            args = body["params"]["arguments"]
            if set(args) != {"vehicle"}:
                return await reject(400)
        elif method in ("initialize", "notifications/initialized", "tools/list"):
            trace(method, "received")
    except (TypeError, KeyError, json.JSONDecodeError):
        return await reject(400)
    # Replay the inspected ASGI body exactly once to the SDK's HTTP transport.
    raw = await request.body()
    pending = True

    async def replay():
        nonlocal pending
        if pending:
            pending = False
            return {"type": "http.request", "body": raw, "more_body": False}
        return await receive()

    await transport(scope, replay, send)
