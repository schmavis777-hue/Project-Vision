"""Kopplung der Android-App: App-Code mit Fingerabdruck, Schlüssel nur mit Token."""
import base64
import json


def test_phone_page_shows_app_code(monkeypatch):
    from fastapi.testclient import TestClient

    from vision import phone, server
    monkeypatch.setattr(phone, "enabled", lambda: True)
    monkeypatch.setattr(phone, "lan_ip", lambda: "192.168.1.20")
    with TestClient(server.app, base_url="http://127.0.0.1") as c:
        s = c.get("/api/phone").json()
    assert s["app_qr"] and s["app_qr"].startswith("<svg")
    from vision import remote
    code = remote.make_code()
    data = json.loads(base64.urlsafe_b64decode(code.removeprefix("VISION-") + "=" * (-len(code) % 4)))
    assert data["u"] == "https://192.168.1.20:8766" and len(data["f"]) == 64 and data["t"] == phone.ensure_token()


def test_phone_keys_need_token_and_skip_secrets(monkeypatch):
    from fastapi.testclient import TestClient

    from vision import server
    from vision.config import settings
    monkeypatch.setattr(settings, "access_token", "geheim123")
    monkeypatch.setattr(server, "_is_local", lambda request: False)
    for k, v in {"GROQ_API_KEY": "gsk_abc", "GEMINI_API_KEY": "AIza_x", "GMAIL_APP_PASSWORD": "mailpw",
                 "TWILIO_AUTH_TOKEN": "twtok", "TELEGRAM_BOT_TOKEN": "tg"}.items():
        monkeypatch.setenv(k, v)
    with TestClient(server.app, base_url="https://192.168.1.20:8766") as c:
        assert c.get("/api/phone/keys").status_code == 401
        keys = c.get("/api/phone/keys", headers={"x-vision-token": "geheim123"}).json()["keys"]
        assert keys == {"groq": "gsk_abc", "gemini": "AIza_x"}
        monkeypatch.setenv("VISION_PHONE_SHARE_KEYS", "0")
        assert c.get("/api/phone/keys", headers={"x-vision-token": "geheim123"}).json()["keys"] == {}
