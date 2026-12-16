"""Erweiterungen ohne den Code anzufassen:

* ~/.vision/plugins/*.py – jede Datei kann Werkzeuge mit ``@tool`` registrieren.
* ~/.vision/mcp.json   – beliebige MCP-Server (Model Context Protocol) einbinden,
  z. B. Dateisystem, GitHub, Notion, Home Assistant …
"""

from __future__ import annotations

import importlib.util
import logging

from .config import settings

log = logging.getLogger("vision.plugins")


def load_plugins() -> list[str]:
    folder = settings.data_dir / "plugins"
    folder.mkdir(exist_ok=True)
    loaded = []
    for path in sorted(folder.glob("*.py")):
        try:
            spec = importlib.util.spec_from_file_location(f"vision_plugin_{path.stem}", path)
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                loaded.append(path.stem)
        except Exception as exc:  # noqa: BLE001
            log.error("Plugin %s fehlerhaft: %s", path.name, exc)
    if loaded:
        log.info("Plugins geladen: %s", ", ".join(loaded))
    return loaded
