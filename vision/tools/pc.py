"""PC-Steuerung – Windows, macOS und Linux. Optionale Pakete werden nur bei Bedarf geladen."""

from __future__ import annotations

import base64
import io
import os
import platform
import shutil
import subprocess
import sys
import webbrowser
from typing import Literal

from ..config import settings
from ..i18n import L
from . import tool

OS = platform.system()  # "Windows" | "Darwin" | "Linux"


def _run(cmd: list[str], timeout: float = 10) -> str:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return (proc.stdout or proc.stderr).strip()


# ---------------------------------------------------------------- Apps & Links
_APP_ALIASES = {
    "Windows": {"rechner": "calc", "calculator": "calc", "notepad": "notepad", "editor": "notepad",
                "explorer": "explorer", "paint": "mspaint", "terminal": "wt", "cmd": "cmd",
                "einstellungen": "ms-settings:", "settings": "ms-settings:", "task manager": "taskmgr"},
    "Darwin": {"rechner": "Calculator", "calculator": "Calculator", "finder": "Finder", "terminal": "Terminal",
               "einstellungen": "System Settings", "notizen": "Notes", "safari": "Safari"},
    "Linux": {"rechner": "gnome-calculator", "calculator": "gnome-calculator", "terminal": "x-terminal-emulator",
              "dateien": "nautilus", "files": "nautilus", "editor": "gedit"},
}
_WEB = {"youtube": "https://youtube.com", "google": "https://google.com", "gmail": "https://mail.google.com",
        "github": "https://github.com", "wikipedia": "https://de.wikipedia.org", "maps": "https://maps.google.com",
        "netflix": "https://netflix.com", "spotify web": "https://open.spotify.com", "chatgpt": "https://chatgpt.com",
        "whatsapp": "https://web.whatsapp.com", "kalender": "https://calendar.google.com"}


@tool(summary=lambda a: f"{L('Öffne', 'Open')} {a.get('name')}")
def open_app(name: str) -> str:
    """Öffnet ein Programm, eine Webseite oder einen Ordner auf dem PC (z. B. "Spotify", "Rechner", "youtube").

    Args:
        name: Programmname, bekannte Website oder URL
    """
    key = name.strip().lower()
    if key in _WEB or key.startswith(("http://", "https://", "www.")):
        url = _WEB.get(key, name if "://" in name else "https://" + name)
        webbrowser.open(url)
        return f"Geöffnet: {url}"
    target = _APP_ALIASES.get(OS, {}).get(key, name)
    try:
        if OS == "Windows":
            if target.endswith(":"):
                os.startfile(target)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["cmd", "/c", "start", "", target], shell=False,
                                 creationflags=0x08000000)  # CREATE_NO_WINDOW
        elif OS == "Darwin":
            subprocess.Popen(["open", "-a", target])
        else:
            exe = shutil.which(target) or shutil.which(key)
            if exe:
                subprocess.Popen([exe], start_new_session=True)
            else:
                subprocess.Popen(["xdg-open", target], start_new_session=True)
    except Exception as exc:  # noqa: BLE001
        return f"Konnte {name} nicht öffnen: {exc}"
    return f"{name} wird geöffnet."


# ---------------------------------------------------------------- Medien & Lautstärke
def _win_key(vk: int, times: int = 1) -> None:
    import ctypes
    for _ in range(times):
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)  # type: ignore[attr-defined]
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)  # type: ignore[attr-defined]


@tool
def media_control(action: Literal["play_pause", "next", "previous", "volume_up", "volume_down", "mute"],
                  steps: int = 1) -> str:
    """Steuert Musik/Video und Lautstärke des PCs.

    Args:
        action: play_pause, next, previous, volume_up, volume_down oder mute
        steps: wie oft (für Lautstärke, je ca. 2-6 %)
    """
    steps = max(1, min(int(steps), 25))
    if OS == "Windows":
        vk = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1, "volume_up": 0xAF,
              "volume_down": 0xAE, "mute": 0xAD}[action]
        _win_key(vk, steps if action.startswith("volume") else 1)
    elif OS == "Darwin":
        scripts = {
            "play_pause": 'tell application "Music" to playpause', "next": 'tell application "Music" to next track',
            "previous": 'tell application "Music" to previous track',
            "volume_up": f"set volume output volume ((output volume of (get volume settings)) + {6 * steps})",
            "volume_down": f"set volume output volume ((output volume of (get volume settings)) - {6 * steps})",
            "mute": "set volume output muted not (output muted of (get volume settings))"}
        _run(["osascript", "-e", scripts[action]])
    else:
        if action in {"play_pause", "next", "previous"}:
            _run(["playerctl", {"play_pause": "play-pause"}.get(action, action)])
        elif action == "mute":
            _run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"])
        else:
            sign = "+" if action == "volume_up" else "-"
            _run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{sign}{5 * steps}%"])
    return "Erledigt."


# ---------------------------------------------------------------- Zwischenablage
@tool
def read_clipboard() -> str:
    """Liest den Text in der Zwischenablage (z. B. "fasse zusammen, was ich kopiert habe")."""
    try:
        import pyperclip
        return pyperclip.paste()[:12000] or "(leer)"
    except Exception:  # noqa: BLE001
        pass
    if OS == "Windows":
        return _run(["powershell", "-NoProfile", "-Command", "Get-Clipboard"])[:12000]
    if OS == "Darwin":
        return _run(["pbpaste"])[:12000]
    return _run(["xclip", "-selection", "clipboard", "-o"])[:12000]


@tool(summary=lambda a: f"{L('In Zwischenablage kopieren', 'Copy to clipboard')} ({len(a.get('text', ''))} {L('Zeichen', 'characters')})")
def write_clipboard(text: str) -> str:
    """Kopiert Text in die Zwischenablage.

    Args:
        text: der zu kopierende Text
    """
    try:
        import pyperclip
        pyperclip.copy(text)
        return "In die Zwischenablage kopiert."
    except Exception:  # noqa: BLE001
        pass
    cmd = {"Windows": ["clip"], "Darwin": ["pbcopy"]}.get(OS, ["xclip", "-selection", "clipboard"])
    subprocess.run(cmd, input=text, text=True, check=False)
    return "In die Zwischenablage kopiert."


# ---------------------------------------------------------------- Bildschirm verstehen
def screenshot_b64(max_side: int = 1600) -> str:
    try:
        import mss
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("Für Bildschirm-Analyse: pip install mss pillow") from exc
    with mss.mss() as sct:
        shot = sct.grab(sct.monitors[1])
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode()


async def describe_image(b64_jpeg: str, question: str) -> str:
    from .. import llm
    msgs = [{"role": "user", "content": [
        {"type": "text", "text": question or "Beschreibe genau, was zu sehen ist. Lies wichtigen Text vor."},
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_jpeg}"}},
    ]}]
    return await llm.complete(msgs, tier="vision", max_tokens=900)


@tool
async def look_at_screen(question: str = "") -> str:
    """Macht einen Screenshot und beantwortet eine Frage dazu ("was ist auf meinem Bildschirm", "erkläre den Fehler").

    Args:
        question: was der Nutzer über den Bildschirm wissen will
    """
    import asyncio
    if os.environ.get("VISION_SCREEN_CLOUD", "1") == "0" and not settings.ollama_vision_model:
        return "Bildschirm-Analyse ist auf lokal beschränkt, aber kein lokales Vision-Modell konfiguriert."
    img = await asyncio.to_thread(screenshot_b64)
    return await describe_image(img, question)


# ---------------------------------------------------------------- System
@tool
def system_info() -> dict[str, object]:
    """Zeigt Akku, CPU-, RAM- und Speicherauslastung des PCs."""
    info: dict[str, object] = {"system": f"{platform.system()} {platform.release()}", "python": sys.version.split()[0]}
    try:
        import psutil
        info["cpu_%"] = psutil.cpu_percent(interval=0.3)
        vm = psutil.virtual_memory()
        info["ram"] = f"{vm.used / 2**30:.1f} / {vm.total / 2**30:.1f} GB ({vm.percent}%)"
        du = psutil.disk_usage(os.path.expanduser("~"))
        info["speicher_frei"] = f"{du.free / 2**30:.0f} GB von {du.total / 2**30:.0f} GB"
        bat = psutil.sensors_battery()
        if bat:
            info["akku"] = f"{bat.percent:.0f}%{' (lädt)' if bat.power_plugged else ''}"
    except ImportError:
        info["hinweis"] = "Mehr Details mit: pip install psutil"
    return info


@tool
def lock_screen() -> str:
    """Sperrt den Bildschirm."""
    if OS == "Windows":
        import ctypes
        ctypes.windll.user32.LockWorkStation()  # type: ignore[attr-defined]
    elif OS == "Darwin":
        _run(["pmset", "displaysleepnow"])
    else:
        _run(["loginctl", "lock-session"])
    return "Bildschirm gesperrt."


@tool(risky=True, summary=lambda a: f"PC: {dict(shutdown=L('herunterfahren', 'shut down'), restart=L('neu starten', 'restart'), sleep=L('Ruhezustand', 'sleep')).get(a.get('action'), a.get('action'))}")
def power(action: Literal["shutdown", "restart", "sleep"]) -> str:
    """Fährt den PC herunter, startet neu oder schickt ihn in den Ruhezustand. Braucht Bestätigung.

    Args:
        action: shutdown, restart oder sleep
    """
    cmds = {
        "Windows": {"shutdown": ["shutdown", "/s", "/t", "5"], "restart": ["shutdown", "/r", "/t", "5"],
                    "sleep": ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"]},
        "Darwin": {"shutdown": ["osascript", "-e", 'tell app "System Events" to shut down'],
                   "restart": ["osascript", "-e", 'tell app "System Events" to restart'],
                   "sleep": ["pmset", "sleepnow"]},
        "Linux": {"shutdown": ["systemctl", "poweroff"], "restart": ["systemctl", "reboot"],
                  "sleep": ["systemctl", "suspend"]},
    }
    subprocess.Popen(cmds[OS][action])
    return f"{action} wird ausgeführt."
