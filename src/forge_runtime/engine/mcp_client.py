"""MCP client using JSON-RPC over stdio without an MCP SDK. Each server runs in its own subprocess. Tools are namespaced as mcp__serverName__toolName to avoid collisions. Configuration is merged from ~/.forge/settings.json, .forge/settings.json, and .mcp.json. Each mcpServers entry specifies command, args, and optional env fields."""

from __future__ import annotations

import asyncio
import json
import os
import shlex
import subprocess
import signal
from pathlib import Path
from typing import Any, Awaitable, Callable

from .ui import print_error, print_info

MCP_TOOL_TIMEOUT_SECONDS = 60.0
MCP_MAX_MESSAGE_BYTES = 8 * 1024 * 1024


class McpToolError(RuntimeError):
    """A valid MCP response explicitly reported a failed tool operation."""

    def __init__(self, result: dict):
        self.result = result
        content = result.get("content") or []
        text = "\n".join(str(item.get("text", "")) for item in content
                         if isinstance(item, dict) and item.get("type") == "text")
        super().__init__("MCP tool failed: " + (text or json.dumps(result, ensure_ascii=False)))


# Each McpConnection owns one MCP server subprocess.


class BorrowedMcpManager:
    """A child may call its inherited tools, but never owns parent processes."""

    def __init__(self, owner: McpManager, allowed_tools: set[str]):
        self._owner = owner
        self._allowed_tools = frozenset(allowed_tools)

    def is_mcp_tool(self, name: str) -> bool:
        return name in self._allowed_tools

    async def call_tool(self, name: str, args: dict) -> str:
        if name not in self._allowed_tools:
            raise ValueError(f"MCP tool not available in this child: {name}")
        return await self._owner.call_tool(name, args)

    async def disconnect_all(self) -> None:
        # The parent's lifetime encloses all child calls and owns cleanup.
        pass


class McpConnection:
    """Manage an MCP server subprocess and its JSON-RPC communication."""

    def __init__(self, server_name: str, command: str, args: list[str] | None = None,
                 env: dict[str, str] | None = None):
        # Configured server name, used for tool prefixes and routing.
        self.server_name = server_name
        # Server executable, such as node, python, or an absolute binary path.
        self.command = command
        # Arguments passed to the server executable.
        self.args = args or []
        # Additional variables merged with the current process environment.
        self.env = env or {}
        # Server subprocess; unset until connected.
        self._process: asyncio.subprocess.Process | None = None
        # Increasing JSON-RPC request ID used to match responses.
        self._next_id = 1
        # Pending requests mapped from JSON-RPC IDs to Futures.
        self._pending: dict[int, asyncio.Future] = {}
        # Background task reading responses from server stdout.
        self._reader_task: asyncio.Task | None = None
        # Drain stderr in the background so a full pipe cannot block the server.
        self._stderr_task: asyncio.Task | None = None
        self._reader_error: Exception | None = None

    async def connect(self) -> None:
        """Start the MCP server subprocess and its background stdout reader."""
        # Merge the current environment with configured overrides.
        merged_env = {**os.environ, **self.env}
        self._reader_error = None
        # Start the MCP server using stdio transport.
        # stdin carries client JSON-RPC requests.
        # stdout carries server JSON-RPC responses.
        # stderr is piped separately from terminal output.
        self._process = await asyncio.create_subprocess_exec(
            self.command, *self.args,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=merged_env,
            start_new_session=os.name != "nt",
            limit=MCP_MAX_MESSAGE_BYTES,
        )
        # Read stdout in the background without blocking connection initialization.
        self._reader_task = asyncio.create_task(self._read_loop())
        self._stderr_task = asyncio.create_task(self._drain_stderr())

    async def _read_loop(self) -> None:
        """Continuously read line-delimited JSON-RPC responses from server stdout."""
        assert self._process and self._process.stdout
        try:
            while True:
                # MCP stdio uses one JSON-RPC message per line.
                line = await self._process.stdout.readline()
                if not line:
                    # An empty read means stdout closed, usually because the process exited.
                    break
                if len(line) > MCP_MAX_MESSAGE_BYTES:
                    raise ValueError(f"MCP message exceeds {MCP_MAX_MESSAGE_BYTES} bytes")
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    # Ignore malformed JSON without interrupting the connection.
                    continue

                # Responses include an ID; notifications usually do not.
                if not isinstance(msg, dict):
                    continue
                msg_id = msg.get("id")
                if msg_id is not None and msg_id in self._pending:
                    fut = self._pending.pop(msg_id)
                    if "error" in msg:
                        # Propagate JSON-RPC errors to the waiting Future.
                        e = msg["error"]
                        if not fut.done():
                            fut.set_exception(
                                RuntimeError(f"MCP error {e.get('code')}: {e.get('message')}")
                            )
                    elif not fut.done():
                        # Return only the result field for successful responses.
                        fut.set_result(msg.get("result"))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self._reader_error = RuntimeError(f"MCP reader failed (message limit {MCP_MAX_MESSAGE_BYTES} bytes): {exc}")
            self._fail_pending(self._reader_error)
        else:
            self._reader_error = RuntimeError(f"MCP server '{self.server_name}' closed")
            self._fail_pending(self._reader_error)

    async def _drain_stderr(self) -> None:
        """Drain stderr continuously to prevent subprocess pipe deadlocks."""
        assert self._process and self._process.stderr
        try:
            while True:
                chunk = await self._process.stderr.read(65536)
                if not chunk:
                    break
        except asyncio.CancelledError:
            raise
        except Exception:
            pass

    def _fail_pending(self, error: Exception) -> None:
        for fut in list(self._pending.values()):
            if not fut.done():
                fut.set_exception(error)
        self._pending.clear()

    async def _send_request(self, method: str, params: dict | None = None) -> Any:
        """Send a JSON-RPC request and wait for the response with the matching ID."""
        if self._reader_error is not None:
            raise RuntimeError(str(self._reader_error))
        assert self._process and self._process.stdin
        # Allocate a unique request ID for the response reader to match.
        req_id = self._next_id
        self._next_id += 1

        # JSON-RPC 2.0 request structure.
        # {
        #   "jsonrpc": "2.0",
        #   "id": 1,
        #   "method": "...",
        #   "params": {...}
        # }
        msg = json.dumps({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}})
        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        self._pending[req_id] = fut
        # Newlines delimit stdio messages.
        try:
            self._process.stdin.write((msg + "\n").encode())
            await self._process.stdin.drain()
            return await fut
        except asyncio.CancelledError:
            self._pending.pop(req_id, None)
            if not fut.done():
                fut.cancel()
            raise
        except Exception:
            self._pending.pop(req_id, None)
            if not fut.done():
                fut.cancel()
            raise

    def _send_notification(self, method: str, params: dict | None = None) -> None:
        """Send a JSON-RPC notification without an ID or response."""
        if not self._process or not self._process.stdin:
            return
        msg = json.dumps({"jsonrpc": "2.0", "method": method, "params": params or {}})
        self._process.stdin.write((msg + "\n").encode())

    async def initialize(self) -> None:
        """Perform the MCP initialization handshake."""
        # Initialize the connection by negotiating protocol version and client information.
        await self._send_request("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "mini-claude", "version": "1.0.0"},
        })
        # Send the initialized notification after a successful handshake.
        self._send_notification("notifications/initialized")

    async def list_tools(self) -> list[dict]:
        """Query the connected server's available tools."""
        result = await self._send_request("tools/list")
        if not result or not isinstance(result.get("tools"), list):
            return []
        # Preserve inputSchema and add serverName for tool prefixes and routing.
        return [
            {
                "name": t["name"],
                "description": t.get("description", ""),
                "inputSchema": t.get("inputSchema"),
                "serverName": self.server_name,
            }
            for t in result["tools"]
        ]

    async def call_tool(self, name: str, args: dict) -> str:
        """Call an MCP tool and return its result as text."""
        result = await self._send_request("tools/call", {"name": name, "arguments": args})
        if isinstance(result, dict) and result.get("isError") is True:
            raise McpToolError(result)
        if isinstance(result, dict) and isinstance(result.get("content"), list):
            # MCP results usually contain content blocks; this agent consumes text blocks.
            text = "\n".join(
                c["text"] for c in result["content"] if c.get("type") == "text"
            )
            if result.get("structuredContent") is not None:
                text += "\n" + json.dumps(result["structuredContent"], ensure_ascii=False)
            return text or json.dumps(result, ensure_ascii=False)
        # Serialize other result formats as JSON to preserve information.
        return json.dumps(result)

    def close(self) -> None:
        """Close the server subprocess and fail all pending requests."""
        if self._reader_task:
            # Stop the background stdout reader.
            self._reader_task.cancel()
            self._reader_task = None
        if self._stderr_task:
            self._stderr_task.cancel()
            self._stderr_task = None
        if self._process:
            try:
                # Kill the subprocess so external MCP servers cannot remain running.
                if getattr(self._process, "stdin", None):
                    self._process.stdin.close()
                if hasattr(self._process, "kill"):
                    if os.name != "nt":
                        os.killpg(self._process.pid, signal.SIGKILL)
                    else:
                        self._process.kill()
            except ProcessLookupError:
                # Ignore the error if the process has already exited.
                pass
            self._process = None
        # Fail pending requests explicitly because a closed connection cannot resolve them.
        self._fail_pending(RuntimeError(f"MCP server '{self.server_name}' closed"))

    async def aclose(self) -> None:
        process = self._process
        tasks = [task for task in (self._reader_task, self._stderr_task) if task]
        self.close()
        await asyncio.gather(*tasks, return_exceptions=True)
        if process:
            await asyncio.wait_for(process.wait(), timeout=5)


# Manage MCP server connections and tool routing.


class McpManager:
    """Manage MCP connections. Authorize process startup with load_and_connect(authorize_start=...), expose discovered tools with get_tool_definitions(), and route namespaced calls with call_tool()."""

    def __init__(self):
        # Connected servers mapped by name.
        self._connections: dict[str, McpConnection] = {}
        # Discovered tool definitions, preserving the MCP schema.
        self._tools: list[dict] = []
        # Prevent duplicate connections; load_and_connect() should initialize only once.
        self._connected = False

    async def load_and_connect(
        self, *, authorize_start: Callable[[str, dict], Awaitable[bool]] | None = None
    ) -> None:
        """Authorize each configured process before connecting and discovering tools."""
        if self._connected:
            return
        self._connected = True

        # Merge global, project, and .mcp.json configuration; later entries override matching names.
        configs = self._load_configs()
        if not configs:
            return

        # Limit each server's initialization and tool discovery to 15 seconds.
        timeout = 15.0

        for name, cfg in configs.items():
            conn = None
            try:
                # Configuration discovery must never implicitly execute project commands.
                startup = {
                    "server_name": name,
                    "command": shlex.join([cfg["command"], *(cfg.get("args") or [])]),
                    "cwd": str(Path.cwd()),
                }
                if authorize_start is None or not await authorize_start("mcp_start", startup):
                    print_info(f"MCP startup denied: {name}")
                    continue
                conn = McpConnection(name, cfg["command"], cfg.get("args"), cfg.get("env"))
                # Connect the process, initialize MCP, then discover tools.
                await conn.connect()
                await asyncio.wait_for(conn.initialize(), timeout=timeout)
                server_tools = await asyncio.wait_for(conn.list_tools(), timeout=timeout)
                # Register the connection only after initialization and discovery succeed.
                self._connections[name] = conn
                self._tools.extend(server_tools)
                print_info(f"MCP connected: {name} ({len(server_tools)} tools)")
            except asyncio.CancelledError:
                if conn is not None:
                    await conn.aclose()
                raise
            except Exception as e:
                # One server's failure must not block others; close failed connections to clean up processes.
                print_error(f"MCP failed to connect: {name}: {e}")
                if conn is not None:
                    await conn.aclose()

    def get_tool_definitions(self) -> list[dict]:
        """Return agent-compatible tool definitions with namespaced MCP names."""
        return [
            {
                # Prefix format: mcp__serverName__toolName.
                # Prefixes avoid collisions with built-in tools and allow reverse routing.
                "name": f"mcp__{t['serverName']}__{t['name']}",
                "description": t.get("description") or f"MCP tool {t['name']} from {t['serverName']}",
                # Anthropic uses input_schema; MCP uses inputSchema.
                "input_schema": t.get("inputSchema") or {"type": "object", "properties": {}},
            }
            for t in self._tools
        ]

    def is_mcp_tool(self, name: str) -> bool:
        """Check whether a tool name belongs to MCP."""
        return name.startswith("mcp__")

    async def call_tool(self, prefixed_name: str, args: dict) -> str:
        """Route a namespaced tool call to its MCP server."""
        # Tool name format: mcp__serverName__toolName.
        parts = prefixed_name.split("__")
        if len(parts) < 3:
            raise ValueError(f"Invalid MCP tool name: {prefixed_name}")
        server_name = parts[1]
        # Rejoin the remaining segments because tool names may contain "__".
        tool_name = "__".join(parts[2:])  # tool name might contain __
        conn = self._connections.get(server_name)
        if not conn:
            raise RuntimeError(f"MCP server '{server_name}' not connected")
        try:
            return await asyncio.wait_for(
                conn.call_tool(tool_name, args), timeout=MCP_TOOL_TIMEOUT_SECONDS
            )
        except asyncio.TimeoutError as exc:
            raise TimeoutError(
                f"MCP tool '{prefixed_name}' timed out after {MCP_TOOL_TIMEOUT_SECONDS:g} seconds"
            ) from exc

    async def disconnect_all(self) -> None:
        """Disconnect all MCP servers and clear the tool cache."""
        await asyncio.gather(*(conn.aclose() for conn in self._connections.values()))
        self._connections.clear()
        self._tools.clear()
        self._connected = False

    # Configuration loading.

    def _load_configs(self) -> dict[str, dict]:
        """Load and merge MCP server configuration in precedence order."""
        merged: dict[str, dict] = {}

        # 1. Global configuration: ~/.forge/settings.json
        global_path = Path.home() / ".forge" / "settings.json"
        self._merge_config_file(global_path, merged)

        # 2. Project configuration: <cwd>/.forge/settings.json
        project_path = Path.cwd() / ".forge" / "settings.json"
        self._merge_config_file(project_path, merged)

        # 3. Claude Code configuration convention: <cwd>/.mcp.json
        mcp_json_path = Path.cwd() / ".mcp.json"
        self._merge_config_file(mcp_json_path, merged)

        return merged

    def _merge_config_file(self, path: Path, target: dict[str, dict]) -> None:
        """Merge mcpServers from one configuration file into target."""
        if not path.exists():
            return
        try:
            raw = json.loads(path.read_text())
            # Support both configuration formats.
            # 1. {"mcpServers": {"name": {...}}}
            # 2. {"name": {...}}
            servers = raw.get("mcpServers", raw)
            for name, config in servers.items():
                # Accept only objects with a command; ignore invalid entries.
                if isinstance(config, dict) and "command" in config:
                    target[name] = config
        except Exception:
            # Skip malformed configuration files rather than preventing agent startup.
            pass
