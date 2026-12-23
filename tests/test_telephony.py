import asyncio
import os
import stat
import sys

import pytest
from fastapi.testclient import TestClient

from vision import scheduler, telephony

BASE = "https://vision-test.example.com"
OWNER = "+41791234567"


@pytest.fixture
def tel(monkeypatch):
    for k, v in {"TWILIO_ACCOUNT_SID": "AC123", "TWILIO_AUTH_TOKEN": "secret-token", "TWILIO_NUMBER": "+41445550000",
                 "VISION_CALL_OWNER": "079 123 45 67", "VISION_PUBLIC_URL": BASE, "VISION_CALL_TTS": "twilio"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("VISION_CALL_PIN", raising=False)
    telephony._calls.clear()
    telephony._recent_calls.clear()
    return TestClient(telephony.voice_app)


def post(client, path, data, token="secret-token", sig=None):
    url = BASE + path
    sig = sig if sig is not None else telephony.signature(url, data, token)
    return client.post(path, data=data, headers={"X-Twilio-Signature": sig})


def test_numbers_normalised(monkeypatch):
    monkeypatch.setenv("VISION_CALL_COUNTRY", "41")
    assert telephony.norm("079 123 45 67") == OWNER
    assert telephony.norm("0041 79 123 45 67") == OWNER
    assert telephony.norm("+41 (79) 123-45-67") == OWNER


def test_signature_roundtrip():
    params = {"CallSid": "CA1", "From": OWNER, "SpeechResult": "Hallo"}
    sig = telephony.signature(BASE + "/voice/turn", params, "tok")
    assert telephony.valid_signature(BASE + "/voice/turn", params, sig, "tok")
    assert not telephony.valid_signature(BASE + "/voice/turn", {**params, "From": "+1999"}, sig, "tok")
    assert not telephony.valid_signature(BASE + "/voice/turn", params, sig, "other")
    assert not telephony.valid_signature(BASE + "/voice/turn", params, "", "tok")


def test_incoming_only_owner_and_signed(tel):
    assert telephony.configured()
    r = post(tel, "/voice/incoming", {"CallSid": "CA1", "From": OWNER})
    assert r.status_code == 200 and "<Gather" in r.text and 'input="speech"' in r.text and "Vision" in r.text
    r = post(tel, "/voice/incoming", {"CallSid": "CA2", "From": "+15550001111"})
    assert "<Hangup/>" in r.text and "<Gather" not in r.text
    assert post(tel, "/voice/incoming", {"CallSid": "CA3", "From": OWNER}, sig="falsch").status_code == 403
    assert post(tel, "/voice/incoming", {"CallSid": "CA3", "From": OWNER}, token="wrong").status_code == 403


def test_conversation_turns(tel, fake_llm):
    fake_llm({"content": "Morgen wird es sonnig, zwanzig Grad."})
    post(tel, "/voice/incoming", {"CallSid": "CA1", "From": OWNER})
    r = post(tel, "/voice/turn", {"CallSid": "CA1", "SpeechResult": "Wie wird das Wetter morgen?"})
    assert "Morgen wird es sonnig" in r.text and "<Gather" in r.text
    r = post(tel, "/voice/turn", {"CallSid": "CA1", "SpeechResult": ""})
    assert "noch da" in r.text
    r = post(tel, "/voice/turn", {"CallSid": "CA1", "SpeechResult": "Okay tschüss"})
    assert "<Hangup/>" in r.text and "CA1" not in telephony._calls


def test_phone_channel_prompt(tel, fake_llm):
    f = fake_llm({"content": "Ja."})
    post(tel, "/voice/incoming", {"CallSid": "CA1", "From": OWNER})
    post(tel, "/voice/turn", {"CallSid": "CA1", "SpeechResult": "Hallo Vision"})
    prompt = f.calls[0]["messages"][0]["content"]
    assert "TELEFONIERST" in prompt and "VORGELESEN" in prompt


def test_pin(tel, monkeypatch):
    monkeypatch.setenv("VISION_CALL_PIN", "4711")
    r = post(tel, "/voice/incoming", {"CallSid": "CA1", "From": OWNER})
    assert 'input="dtmf"' in r.text and 'numDigits="4"' in r.text
    r = post(tel, "/voice/turn", {"CallSid": "CA1", "SpeechResult": "Lies meine Mails"})
    assert r.text.endswith("<Hangup/></Response>")  # ohne PIN kein Zugriff
    r = post(tel, "/voice/pin", {"CallSid": "CA1", "Digits": "1111"})
    assert 'input="dtmf"' in r.text
    r = post(tel, "/voice/pin", {"CallSid": "CA1", "Digits": "4711"})
    assert 'input="speech"' in r.text


async def test_slow_answer_redirects(tel):
    call = telephony.Call(sid="CA9", conv="c9", authed=True)

    async def slow():
        await asyncio.sleep(0.3)
        return "Fertig nachgeschaut.", "c9"
    call.job = asyncio.create_task(slow())
    r = await telephony._answer_or_wait(call, budget=0.05)
    assert b"<Redirect" in r.body and b"/voice/wait" in r.body
    r = await telephony._answer_or_wait(call, budget=1)
    assert b"Fertig nachgeschaut" in r.body


async def test_outbound_without_tunnel_uses_twiml(tel, monkeypatch):
    sent = []

    async def fake_twilio(method, path, data=None, params=None):
        sent.append((method, path, data))
        return {"sid": "CA42"}
    monkeypatch.setattr(telephony, "_twilio", fake_twilio)
    monkeypatch.setattr(telephony, "_running", False)
    res = await telephony.call_owner("Zahnarzt in 30 Minuten")
    assert res == "Ich rufe dich jetzt an."
    _, path, data = sent[0]
    assert path == "/Calls.json" and data["To"] == OWNER and data["From"] == "+41445550000"
    assert "Zahnarzt" in data["Twiml"] and "Url" not in data


async def test_outbound_with_tunnel_allows_reply(tel, monkeypatch):
    sent = []

    async def fake_twilio(method, path, data=None, params=None):
        sent.append(data)
        return {"sid": "CA43"}
    monkeypatch.setattr(telephony, "_twilio", fake_twilio)
    monkeypatch.setattr(telephony, "_running", True)
    await telephony.call_owner("Dein Build ist fehlgeschlagen.")
    url = sent[0]["Url"]
    assert url.startswith(BASE + "/voice/outbound?m=")
    path = url[len(BASE):]
    r = post(tel, path, {"CallSid": "CA43", "From": "+41445550000"})
    assert "Build ist fehlgeschlagen" in r.text and "<Gather" in r.text
    assert telephony._calls["CA43"].authed


async def test_rate_limit(tel, monkeypatch):
    async def fake_twilio(*a, **k):
        return {"sid": "x"}
    monkeypatch.setattr(telephony, "_twilio", fake_twilio)
    monkeypatch.setenv("VISION_CALL_MAX_PER_HOUR", "2")
    assert "rufe" in await telephony.call_owner("a")
    assert "rufe" in await telephony.call_owner("b")
    assert "Limit" in await telephony.call_owner("c")


async def test_reminder_and_live_calls(tel, monkeypatch, fresh_store):
    calls = []

    async def fake_call(msg):
        calls.append(msg)
        return "ok"
    monkeypatch.setattr(telephony, "call_owner", fake_call)
    monkeypatch.setattr(scheduler, "_notifiers", [telephony._on_event])
    monkeypatch.setattr(scheduler, "_desktop_toast", lambda *a: None)
    import time
    fresh_store.add_reminder("Tee", time.time() - 1)
    fresh_store.add_reminder("Zahnarzt", time.time() - 1, call=True)
    assert await scheduler.tick() == 2
    assert calls == ["Hier ist Vision mit einer Erinnerung: Zahnarzt."]
    monkeypatch.setenv("VISION_CALL_REMINDERS", "all")
    await telephony._on_event({"type": "reminder", "text": "Tee"})
    assert len(calls) == 2
    monkeypatch.setattr(telephony, "_last_live_call", 0.0)
    await telephony._on_event({"type": "live", "text": "Phishing-Seite!", "urgent": True})
    await telephony._on_event({"type": "live", "text": "Noch was", "urgent": True})  # Abkühlzeit
    await telephony._on_event({"type": "live", "text": "Tipp", "urgent": False})
    assert len(calls) == 3 and "Phishing" in calls[2]


async def test_configure_number(tel, monkeypatch):
    seen = []

    async def fake_twilio(method, path, data=None, params=None):
        seen.append((method, path, data, params))
        return {"incoming_phone_numbers": [{"sid": "PN1"}]} if method == "GET" else {}
    monkeypatch.setattr(telephony, "_twilio", fake_twilio)
    assert await telephony.configure_number()
    assert seen[0][3] == {"PhoneNumber": "+41445550000"}
    assert seen[1][1] == "/IncomingPhoneNumbers/PN1.json" and seen[1][2]["VoiceUrl"] == BASE + "/voice/incoming"


@pytest.mark.skipif(sys.platform == "win32", reason="Shell-Skript")
async def test_quick_tunnel_reads_url(tmp_path, monkeypatch):
    from vision import tunnel
    fake = tmp_path / "cloudflared"
    fake.write_text("#!/bin/sh\necho 'INF |  https://happy-cat-12.trycloudflare.com  |' >&2\n")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setattr(tunnel, "find_cloudflared", lambda: str(fake))
    got = []

    async def on_url(u):
        got.append(u)
    await tunnel.quick_tunnel(8767, on_url, restarts=1)
    assert got == ["https://happy-cat-12.trycloudflare.com"]


def test_call_tool_only_when_configured(tel, monkeypatch):
    from vision import tools
    tools.load_builtin()
    assert tools.REGISTRY["call_me"].is_enabled()
    monkeypatch.delenv("TWILIO_AUTH_TOKEN")
    assert not tools.REGISTRY["call_me"].is_enabled()
    assert "call" in tools.REGISTRY["set_reminder"].parameters["properties"]


def test_status_shows_calls(tel, monkeypatch):
    monkeypatch.setenv("VISION_CALL_AUTOCONFIG", "0")
    from vision.server import app
    with TestClient(app, base_url="http://127.0.0.1") as c:
        info = c.get("/api/status").json()["calls"]
    assert info["configured"] and info["owner"] == ["+4179…67"] and os.environ["TWILIO_NUMBER"] == info["number"]
