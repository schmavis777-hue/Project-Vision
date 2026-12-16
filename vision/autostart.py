"""„Mit dem PC starten“ – Windows (Registry Run-Key), macOS (LaunchAgent), Linux (XDG-Autostart).

Gestartet wird der Desktop-Modus (Widget + Tray) ohne Konsolenfenster.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP = "Vision"


def _pythonw() -> str:
    exe = Path(sys.executable)
    if sys.platform == "win32":
        w = exe.with_name("pythonw.exe")
        return str(w if w.exists() else exe)
    return str(exe)


def command(voice: bool = False) -> list[str]:
    cmd = [_pythonw(), "-m", "vision", "desktop"]
    if voice:
        cmd.append("--voice")
    return cmd


# ------------------------------------------------------------------ Windows
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _win_get() -> str | None:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
            return winreg.QueryValueEx(k, APP)[0]
    except OSError:
        return None


def _win_set(enabled: bool, voice: bool) -> None:
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            value = " ".join(f'"{c}"' if " " in c else c for c in command(voice))
            winreg.SetValueEx(k, APP, 0, winreg.REG_SZ, value)
        else:
            try:
                winreg.DeleteValue(k, APP)
            except OSError:
                pass


# ------------------------------------------------------------------ macOS
def _mac_path() -> Path:
    return Path.home() / "Library/LaunchAgents/com.vision.assistant.plist"


def _mac_set(enabled: bool, voice: bool) -> None:
    p = _mac_path()
    if not enabled:
        p.unlink(missing_ok=True)
        return
    args = "".join(f"<string>{c}</string>" for c in command(voice))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.vision.assistant</string>
<key>ProgramArguments</key><array>{args}</array>
<key>RunAtLoad</key><true/>
<key>WorkingDirectory</key><string>{Path.home()}</string>
</dict></plist>
""", encoding="utf-8")


# ------------------------------------------------------------------ Linux
def _linux_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "autostart/vision.desktop"


def _linux_set(enabled: bool, voice: bool) -> None:
    p = _linux_path()
    if not enabled:
        p.unlink(missing_ok=True)
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("[Desktop Entry]\nType=Application\nName=Vision\nComment=Persönlicher KI-Assistent\n"
                 f"Exec={' '.join(command(voice))}\nX-GNOME-Autostart-enabled=true\n", encoding="utf-8")


# ------------------------------------------------------------------ öffentlich
def is_enabled() -> bool:
    if sys.platform == "win32":
        return _win_get() is not None
    if sys.platform == "darwin":
        return _mac_path().exists()
    return _linux_path().exists()


def set_enabled(enabled: bool, voice: bool = False) -> bool:
    if sys.platform == "win32":
        _win_set(enabled, voice)
    elif sys.platform == "darwin":
        _mac_set(enabled, voice)
    else:
        _linux_set(enabled, voice)
    return is_enabled()
