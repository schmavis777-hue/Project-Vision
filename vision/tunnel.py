"""Öffentliche Adresse ohne Router-Einstellungen: Cloudflare Quick Tunnel.

``cloudflared tunnel --url http://127.0.0.1:8767`` baut eine ausgehende
Verbindung zu Cloudflare auf und bekommt eine zufällige Adresse
``https://….trycloudflare.com``. Kostenlos, ohne Konto. Die Adresse ändert
sich bei jedem Neustart – Vision trägt sie dann automatisch bei Twilio ein.

Für eine feste Adresse: eigener (benannter) Cloudflare-Tunnel und
``VISION_PUBLIC_URL=https://vision.deine-domain.ch`` setzen.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import shutil
from collections.abc import Awaitable, Callable
from pathlib import Path

log = logging.getLogger("vision.tunnel")
URL_RX = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def find_cloudflared() -> str | None:
    exe = shutil.which("cloudflared")
    if exe:
        return exe
    for p in (Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "cloudflared/cloudflared.exe",
              Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "cloudflared/cloudflared.exe",
              Path.home() / ".vision/bin/cloudflared", Path("/usr/local/bin/cloudflared")):
        if p.is_file():
            return str(p)
    return None


async def quick_tunnel(port: int, on_url: Callable[[str], Awaitable[None]], restarts: int = 1_000_000) -> None:
    exe = find_cloudflared()
    if not exe:
        log.warning("cloudflared nicht gefunden – Vision ist nicht von aussen anrufbar. "
                    "Installieren: Windows 'winget install Cloudflare.cloudflared', "
                    "Debian siehe Anleitung. Rückrufe (Vision ruft dich an) gehen trotzdem.")
        return
    for i in range(restarts):
        proc = await asyncio.create_subprocess_exec(
            exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}",
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
        assert proc.stderr is not None
        try:
            async for raw in proc.stderr:
                m = URL_RX.search(raw.decode(errors="replace"))
                if m:
                    log.info("Tunnel aktiv: %s", m.group(0))
                    await on_url(m.group(0))
            await proc.wait()
        except asyncio.CancelledError:
            proc.terminate()
            raise
        if i < restarts - 1:
            log.warning("Tunnel beendet (Code %s) – starte in 15 s neu", proc.returncode)
            await asyncio.sleep(15)
