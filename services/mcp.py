"""Both ends of a private MCP connection: the server guard and the client session."""

import asyncio
import json
from contextlib import asynccontextmanager

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from starlette.requests import Request
from starlette.responses import JSONResponse

from services.common import REVISION, TLS, authorized, trace


def guarded(server, key, *arguments):
    """Admit only the one caller that holds this key, and only the expected calls."""
    transport = server.streamable_http_app()

    async def app(scope, receive, send):
        if scope["type"] != "http":
            return await transport(scope, receive, send)
        request = Request(scope, receive)

        async def reject(status):
            return await JSONResponse(
                {"error": "Request rejected"}, status_code=status
            )(scope, receive, send)

        if request.url.path != "/mcp" or not authorized(request.headers, key):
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
                if len(args) != 1 or not set(args) <= set(arguments):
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

    return app


@asynccontextmanager
async def tools(url, key, expected, seconds):
    """Open a session and yield call(tool, arguments). Only `expected` tools may exist."""
    headers = {"Authorization": "Bearer " + key}
    async with (
        asyncio.timeout(seconds),
        httpx.AsyncClient(
            headers=headers, trust_env=False, verify=TLS, timeout=15
        ) as client,
        streamable_http_client(url, http_client=client) as (read, write, _),
        ClientSession(read, write) as session,
    ):
        hello = await session.initialize()
        if hello.protocolVersion != REVISION:
            raise ValueError("Protocol revision mismatch")
        listed = (await session.list_tools()).tools
        if {t.name for t in listed} != expected or not all(
            t.outputSchema for t in listed
        ):
            raise ValueError("Invalid catalogue")

        async def call(tool, arguments):
            result = await session.call_tool(tool, arguments)
            if result.isError:
                raise ValueError("Search failed")
            return result.structuredContent

        yield call
