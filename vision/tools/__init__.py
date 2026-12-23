"""Werkzeug-Registry. Ein neues Werkzeug ist eine Python-Funktion mit @tool:

    @tool
    def wuerfeln(seiten: int = 6) -> str:
        "Würfelt eine Zahl zwischen 1 und `seiten`."
        return str(random.randint(1, seiten))

Typ-Hinweise und Docstring werden automatisch zum JSON-Schema für das Modell.
``risky=True`` bedeutet: Vision fragt erst nach deinem „Ja“.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import re
import typing
from dataclasses import dataclass
from typing import Any, Callable

_PY_TO_JSON = {str: "string", int: "integer", float: "number", bool: "boolean", list: "array", dict: "object"}


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    fn: Callable[..., Any]
    risky: bool = False
    enabled: Callable[[], bool] | None = None
    summary: Callable[[dict[str, Any]], str] | None = None
    remote: bool = False  # läuft auf dem verbundenen PC (Server-Modus)

    def is_enabled(self) -> bool:
        if not self.remote:
            from ..remote import PC_TOOLS, role
            if self.name in PC_TOOLS and role() == "server":
                return False  # auf dem Server nur über den verbundenen PC
        return self.enabled() if self.enabled else True

    def schema(self) -> dict[str, Any]:
        return {"type": "function", "function": {
            "name": self.name, "description": self.description, "parameters": self.parameters}}

    def describe_call(self, args: dict[str, Any]) -> str:
        if self.summary:
            try:
                return self.summary(args)
            except Exception:  # noqa: BLE001
                pass
        return f"{self.name}({json.dumps(args, ensure_ascii=False)[:200]})"

    async def run(self, args: dict[str, Any]) -> str:
        sig = inspect.signature(self.fn)
        clean = {k: v for k, v in args.items() if k in sig.parameters}
        if inspect.iscoroutinefunction(self.fn):
            result = await self.fn(**clean)
        else:
            result = await asyncio.to_thread(self.fn, **clean)
        if isinstance(result, str):
            return result
        return json.dumps(result, ensure_ascii=False, default=str)


REGISTRY: dict[str, Tool] = {}


def _param_docs(doc: str) -> dict[str, str]:
    """Liest Zeilen wie ``ort: Stadtname`` aus dem Docstring-Abschnitt Args/Parameter."""
    out: dict[str, str] = {}
    for line in doc.splitlines():
        m = re.match(r"\s+(\w+)\s*(?:\([^)]*\))?\s*:\s*(.+)", line)
        if m:
            out[m.group(1)] = m.group(2).strip()
    return out


def _json_type(hint: Any) -> dict[str, Any]:
    origin = typing.get_origin(hint)
    args = typing.get_args(hint)
    if origin is typing.Union or str(origin) == "<class 'types.UnionType'>":
        non_none = [a for a in args if a is not type(None)]
        return _json_type(non_none[0]) if non_none else {"type": "string"}
    if origin is typing.Literal:
        return {"type": "string", "enum": list(args)}
    if origin in (list, typing.List):
        return {"type": "array", "items": _json_type(args[0]) if args else {"type": "string"}}
    return {"type": _PY_TO_JSON.get(hint, "string")}


def tool(fn: Callable[..., Any] | None = None, *, name: str | None = None, risky: bool = False,
         enabled: Callable[[], bool] | None = None,
         summary: Callable[[dict[str, Any]], str] | None = None) -> Any:
    def wrap(f: Callable[..., Any]) -> Callable[..., Any]:
        doc = inspect.getdoc(f) or ""
        description = doc.split("\n\n")[0].strip()
        pdocs = _param_docs(doc)
        hints = typing.get_type_hints(f)
        props: dict[str, Any] = {}
        required: list[str] = []
        for pname, p in inspect.signature(f).parameters.items():
            schema = _json_type(hints.get(pname, str))
            if pname in pdocs:
                schema["description"] = pdocs[pname]
            props[pname] = schema
            if p.default is inspect.Parameter.empty:
                required.append(pname)
        params: dict[str, Any] = {"type": "object", "properties": props}
        if required:
            params["required"] = required
        t = Tool(name or f.__name__, description, params, f, risky, enabled, summary)
        REGISTRY[t.name] = t
        return f

    return wrap(fn) if fn else wrap


def active_tools() -> list[Tool]:
    load_builtin()
    return [t for t in REGISTRY.values() if t.is_enabled()]


def schemas() -> list[dict[str, Any]]:
    return [t.schema() for t in active_tools()]


def get(name: str) -> Tool | None:
    load_builtin()
    return REGISTRY.get(name)


_loaded = False


def load_builtin() -> None:
    global _loaded
    if _loaded:
        return
    _loaded = True
    from . import builtin, comms, office, pc, web  # noqa: F401  (registrieren sich selbst)
    from .. import live, missions, team  # noqa: F401
    from .. import plugins
    plugins.load_plugins()
