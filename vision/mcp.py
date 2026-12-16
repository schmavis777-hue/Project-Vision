"""Minimaler MCP-Client (stdio, JSON-RPC 2.0).

~/.vision/mcp.json:

    {
      "servers": {
        "files": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "C:/Users/me/Notes"]},
        "github": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-github"],
                   "env": {"GITHUB_PERSONAL_ACCESS_TOKEN": "..."}, "trusted": false}
      }
    }

Werkzeuge erscheinen als ``<server>__<tool>``. Ohne ``"trusted": true`` fragt
Vision vor jedem Aufruf nach Bestätigung.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Any

from .config import settings
from .tools import REGISTRY, Tool

log = logging.getLogger("vision.mcp")


class MCPServer:
    def __init__(self, name: str, command: str, args: list[str], env: dict[str, str]) -> None:
        self.name, self.command, self.args, self.env = name, command, args, env
        self.proc: asyncio.subprocess.Process | None = None
        self._id = 0
        self._pending: dict[int, asyncio.Future[Any]] = {}
        self._reader: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        self.proc = await asyncio.create_subprocess_exec(
            self.command, *self.args, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, env={**os.environ, **self.env}, limit=16 * 2**20)
        self._reader = asyncio.create_task(self._read_loop())
        await self.request("initialize", {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "vision", "version": "1.0"}})
        await self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    async def _send(self, obj: dict[str, Any]) -> None:
        assert self.proc and self.proc.stdin
        self.proc.stdin.write((json.dumps(obj) + "\n").encode())
        await self.proc.stdin.drain()

    async def _read_loop(self) -> None:
        assert self.proc and self.proc.stdout
        while True:
            line = await self.proc.stdout.readline()
            if not line:
                break
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            fut = self._pending.pop(msg.get("id"), None) if "id" in msg else None
            if fut and not fut.done():
                if "error" in msg:
                    fut.set_exception(RuntimeError(msg["error"].get("message", "MCP-Fehler")))
                else:
                    fut.set_result(msg.get("result"))
        for fut in self._pending.values():
            if not fut.done():
                fut.set_exception(RuntimeError(f"MCP-Server {self.name} beendet"))

    async def request(self, method: str, params: dict[str, Any] | None = None, timeout: float = 60) -> Any:
        async with self._lock:
            self._id += 1
            rid = self._id
        fut: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
        self._pending[rid] = fut
        await self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        return await asyncio.wait_for(fut, timeout)

    async def stop(self) -> None:
        if self.proc and self.proc.returncode is None:
            self.proc.terminate()


_servers: dict[str, MCPServer] = {}


async def start_all() -> list[str]:
    cfg_path = settings.data_dir / "mcp.json"
    if not cfg_path.exists():
        return []
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        log.error("mcp.json ungültig: %s", exc)
        return []
    names = []
    for name, spec in (cfg.get("servers") or {}).items():
        srv = MCPServer(name, spec["command"], spec.get("args", []), spec.get("env", {}))
        try:
            await asyncio.wait_for(srv.start(), 30)
            listing = await srv.request("tools/list")
        except Exception as exc:  # noqa: BLE001
            log.error("MCP-Server %s startet nicht: %s", name, exc)
            await srv.stop()
            continue
        _servers[name] = srv
        trusted = bool(spec.get("trusted"))
        for t in listing.get("tools", []):
            _register(srv, t, trusted)
        names.append(name)
        log.info("MCP %s: %d Werkzeuge", name, len(listing.get("tools", [])))
    return names


def _register(srv: MCPServer, t: dict[str, Any], trusted: bool) -> None:
    tool_name = t["name"]

    async def call(**kwargs: Any) -> str:
        res = await srv.request("tools/call", {"name": tool_name, "arguments": kwargs})
        parts = [c.get("text", "") for c in res.get("content", []) if c.get("type") == "text"]
        return "\n".join(parts) or json.dumps(res, ensure_ascii=False)[:4000]

    full = f"{srv.name}__{tool_name}"[:64]
    schema = t.get("inputSchema") or {"type": "object", "properties": {}}
    tool = Tool(full, (t.get("description") or tool_name)[:1000], schema, call, risky=not trusted)
    # MCP-Argumente sind dynamisch → Signatur-Filter umgehen
    tool.run = _runner(call)  # type: ignore[method-assign]
    REGISTRY[full] = tool


def _runner(call: Any) -> Any:
    async def run(args: dict[str, Any]) -> str:
        return await call(**args)
    return run


async def stop_all() -> None:
    for srv in _servers.values():
        await srv.stop()
