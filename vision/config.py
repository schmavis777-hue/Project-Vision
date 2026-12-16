"""Eine einzige Konfigurationsquelle: ~/.vision/.env (oder Umgebungsvariablen).

Kein TOML, kein OmniRoute, keine verstreuten Dateien. Jeder Schlüssel ist
optional – Vision erkennt selbst, welche KI-Anbieter verfügbar sind.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

HOME = Path(os.environ.get("VISION_HOME", Path.home() / ".vision")).expanduser()
ENV_FILE = HOME / ".env"


def _load_env_file(path: Path) -> None:
    """Minimaler .env-Parser (KEY=VALUE, # Kommentare). Echte Umgebung gewinnt."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _flag(name: str, default: bool = False) -> bool:
    val = _env(name)
    if not val:
        return default
    return val.lower() in {"1", "true", "yes", "on", "ja"}


@dataclass
class Settings:
    name: str = "Vision"
    user_name: str = ""
    language: str = "auto"
    home_city: str = ""
    host: str = "127.0.0.1"
    port: int = 8765
    access_token: str = ""          # Pflicht, sobald host nicht localhost ist
    # Modelle
    fast_model: str = ""            # überschreibt die automatische Wahl
    smart_model: str = ""
    vision_model: str = ""
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3:4b"
    ollama_vision_model: str = ""
    # Fähigkeiten
    allow_shell: bool = False
    allow_file_write: bool = True
    file_roots: list[Path] = field(default_factory=list)
    max_agent_steps: int = 8
    # Integrationen
    telegram_token: str = ""
    telegram_chat_id: str = ""
    gmail_address: str = ""
    gmail_app_password: str = ""
    imap_host: str = ""            # leer = automatisch anhand der Adresse
    smtp_host: str = ""            # host oder host:port
    calendar_ics: str = ""
    tavily_key: str = ""

    @property
    def data_dir(self) -> Path:
        HOME.mkdir(parents=True, exist_ok=True)
        return HOME

    @property
    def db_path(self) -> Path:
        return self.data_dir / "vision.db"


def load() -> Settings:
    _load_env_file(ENV_FILE)
    _load_env_file(Path.cwd() / ".env")
    roots = [Path(p).expanduser() for p in _env("VISION_FILE_ROOTS").split(os.pathsep) if p.strip()]
    if not roots:
        home = Path.home()
        roots = [p for p in (home / "Documents", home / "Desktop", home / "Downloads") if p.exists()] or [home]
    return Settings(
        name=_env("VISION_NAME", "Vision"),
        user_name=_env("VISION_USER_NAME"),
        language=_env("VISION_LANGUAGE", "auto"),
        home_city=_env("VISION_HOME_CITY"),
        host=_env("VISION_HOST", "127.0.0.1"),
        port=int(_env("VISION_PORT", "8765") or 8765),
        access_token=_env("VISION_TOKEN"),
        fast_model=_env("VISION_FAST_MODEL"),
        smart_model=_env("VISION_SMART_MODEL"),
        vision_model=_env("VISION_VISION_MODEL"),
        ollama_url=_env("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/"),
        ollama_model=_env("VISION_OLLAMA_MODEL", "qwen3:4b"),
        ollama_vision_model=_env("VISION_OLLAMA_VISION_MODEL"),
        allow_shell=_flag("VISION_ALLOW_SHELL"),
        allow_file_write=_flag("VISION_ALLOW_FILE_WRITE", True),
        file_roots=roots,
        max_agent_steps=int(_env("VISION_MAX_STEPS", "8") or 8),
        telegram_token=_env("TELEGRAM_BOT_TOKEN"),
        telegram_chat_id=_env("TELEGRAM_CHAT_ID"),
        gmail_address=_env("EMAIL_ADDRESS") or _env("GMAIL_ADDRESS"),
        gmail_app_password=_env("EMAIL_PASSWORD") or _env("GMAIL_APP_PASSWORD"),
        imap_host=_env("EMAIL_IMAP_HOST"),
        smtp_host=_env("EMAIL_SMTP_HOST"),
        calendar_ics=_env("GOOGLE_CALENDAR_ICS"),
        tavily_key=_env("TAVILY_API_KEY"),
    )


def set_env(key: str, value: str) -> None:
    """Einstellung dauerhaft in ~/.vision/.env speichern und sofort aktiv setzen."""
    HOME.mkdir(parents=True, exist_ok=True)
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []
    lines = [ln for ln in lines if not ln.startswith(f"{key}=")]
    if value != "":
        lines.append(f"{key}={value}")
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if value == "":
        os.environ.pop(key, None)
    else:
        os.environ[key] = value


settings = load()
