"""Handy-Zugang: Vision läuft auf dem PC, das Handy verbindet sich über das Heimnetz.

* Zweiter Server auf Port 8766 mit HTTPS (selbst signiertes Zertifikat), damit
  Mikrofon und „Zum Startbildschirm hinzufügen“ im Handy-Browser funktionieren.
* Zugriff nur mit geheimem Token – steckt im QR-Code, den du einmal scannst.
* Der PC-Zugang (localhost:8765) bleibt unverändert und ohne Token.

Unterwegs (außerhalb des WLANs): Telegram-Bot nutzen oder Tailscale installieren.
"""

from __future__ import annotations

import datetime as dt
import ipaddress
import os
import secrets
import socket
from pathlib import Path

from .config import ENV_FILE, settings

PHONE_PORT = int(os.environ.get("VISION_PHONE_PORT", "8766") or 8766)


def enabled() -> bool:
    return os.environ.get("VISION_PHONE", "").lower() in {"1", "true", "yes", "ja", "on"}


def lan_ip() -> str:
    """IP-Adresse des PCs im Heimnetz (ohne dass Daten gesendet werden)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def _set_env(key: str, value: str) -> None:
    ENV_FILE.parent.mkdir(parents=True, exist_ok=True)
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []
    lines = [ln for ln in lines if not ln.startswith(f"{key}=")] + [f"{key}={value}"]
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.environ[key] = value


def ensure_token() -> str:
    if not settings.access_token:
        token = secrets.token_urlsafe(18)
        _set_env("VISION_TOKEN", token)
        settings.access_token = token
    return settings.access_token


def set_enabled(on: bool) -> None:
    _set_env("VISION_PHONE", "1" if on else "0")
    if on:
        ensure_token()


def cert_paths() -> tuple[Path, Path]:
    return settings.data_dir / "phone-cert.pem", settings.data_dir / "phone-key.pem"


def ensure_cert() -> tuple[str, str] | None:
    """Selbst signiertes Zertifikat für die LAN-Adresse(n) erzeugen (einmalig, 5 Jahre gültig)."""
    cert_file, key_file = cert_paths()
    ip = lan_ip()
    marker = settings.data_dir / "phone-cert.ip"
    if cert_file.exists() and key_file.exists() and marker.exists() and marker.read_text() == ip:
        return str(cert_file), str(key_file)
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.x509.oid import NameOID
    except ImportError:
        return None
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Vision")])
    alt: list[x509.GeneralName] = [x509.DNSName("localhost"), x509.DNSName(socket.gethostname())]
    for a in {ip, "127.0.0.1"}:
        alt.append(x509.IPAddress(ipaddress.ip_address(a)))
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(days=1))
            .not_valid_after(now + dt.timedelta(days=5 * 365))
            .add_extension(x509.SubjectAlternativeName(alt), critical=False)
            .sign(key, hashes.SHA256()))
    key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    marker.write_text(ip)
    try:
        key_file.chmod(0o600)
    except OSError:
        pass
    return str(cert_file), str(key_file)


def scheme() -> str:
    return "https" if ensure_cert() else "http"


def pair_url() -> str:
    return f"{scheme()}://{lan_ip()}:{PHONE_PORT}/?token={ensure_token()}"


def qr_svg(data: str) -> str | None:
    try:
        import segno
    except ImportError:
        return None
    return segno.make(data, error="m").svg_inline(scale=6, dark="#01070c", light="#ffffff", border=3)  # dunkel auf weiß: jede Kamera liest es


def print_qr(data: str) -> None:
    try:
        import segno
        segno.make(data, error="m").terminal(compact=True)
    except Exception:  # noqa: BLE001
        pass


def server_config() -> dict[str, object]:
    """Argumente für den zweiten uvicorn-Server (HTTPS im Heimnetz)."""
    cfg: dict[str, object] = {"host": "0.0.0.0", "port": PHONE_PORT}  # noqa: S104
    paths = ensure_cert()
    if paths:
        cfg["ssl_certfile"], cfg["ssl_keyfile"] = paths
    return cfg
