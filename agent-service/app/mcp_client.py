"""MCP client used by the agents.

    async with ToolBox("quality") as tools:
        names = tools.names                      # discovered with list_tools()
        nulls = await tools.call("check_null_values", file_path=path)

Transport: streamable HTTP when MCP_<SERVER>_URL is set (Docker), otherwise the
server script is spawned over stdio (local development, CLI).
Every tool call becomes a "tool" span in the Langfuse trace.
"""
from __future__ import annotations

import json
import sys
import time
from typing import Any

from mcp import Client, StdioServerParameters

from . import config, tracing

SCRIPTS = {
    "inspection": "inspection_server.py",
    "quality": "quality_server.py",
    "preparation": "preparation_server.py",
}


class TransientError(RuntimeError):
    """A temporary failure (server unreachable...). The Celery task retries on this."""


class ToolCallError(RuntimeError):
    """The tool ran and reported an error (bad file...). Retrying will not help."""


def _target(server: str):
    url = config.MCP_URLS.get(server)
    if url:
        return url
    script = config.MCP_SERVERS_DIR / SCRIPTS[server]
    return StdioServerParameters(command=sys.executable, args=[str(script)], cwd=str(config.MCP_SERVERS_DIR))


class ToolBox:
    def __init__(self, server: str):
        self.server = server
        self._client: Client | None = None
        self.names: list[str] = []
        self.calls: list[dict[str, Any]] = []

    async def __aenter__(self) -> "ToolBox":
        try:
            self._client = Client(_target(self.server), read_timeout_seconds=config.MCP_TIMEOUT)
            await self._client.__aenter__()
            tools = await self._client.list_tools()
        except Exception as exc:
            raise TransientError(f"MCP server '{self.server}' unavailable: {root_cause(exc)}") from exc
        self.names = [t.name for t in tools.tools]
        return self

    async def __aexit__(self, *exc_info) -> None:
        if self._client is not None:
            try:
                await self._client.__aexit__(*exc_info)
            except Exception:
                pass

    async def call(self, tool: str, **arguments: Any) -> dict[str, Any]:
        if tool not in self.names:
            raise ToolCallError(f"Tool '{tool}' is not offered by MCP server '{self.server}' ({self.names})")
        start = time.perf_counter()
        with tracing.span(f"tool:{tool}", as_type="tool", input={"server": self.server, "arguments": _short(arguments)}) as obs:
            try:
                result = await self._client.call_tool(tool, arguments)
            except Exception as exc:
                raise TransientError(f"MCP call {self.server}.{tool} failed: {root_cause(exc)}") from exc
            text = " ".join(getattr(c, "text", "") for c in result.content)
            if result.is_error:
                raise ToolCallError(text or f"Tool {tool} failed")
            data = result.structured_content
            if data is None:
                data = json.loads(text) if text else {}
            tracing.update_observation(obs, output=_short(data))
        self.calls.append({"server": self.server, "tool": tool,
                           "duration_ms": int((time.perf_counter() - start) * 1000)})
        return data


def root_cause(exc: BaseException) -> str:
    """anyio wraps connection errors in ExceptionGroups: show the innermost real error."""
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    while exc.__cause__ is not None and str(exc) == "":
        exc = exc.__cause__
    return f"{type(exc).__name__}: {exc}"


def _short(value: Any, limit: int = 4000) -> Any:
    """Keep trace payloads small: big inputs/outputs are truncated."""
    try:
        text = json.dumps(value, default=str)
    except Exception:
        return str(value)[:limit]
    return value if len(text) <= limit else text[:limit] + "...(truncated)"
