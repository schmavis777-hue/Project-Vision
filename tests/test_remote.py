import asyncio
import json

import pytest

from vision import remote, tools


class FakeWS:
    def __init__(self):
        self.sent = []

    async def send_text(self, text):
        self.sent.append(json.loads(text))

    async def close(self, code=1000):
        pass


def test_code_roundtrip(monkeypatch):
    monkeypatch.setenv("VISION_ROLE", "server")
    monkeypatch.setenv("VISION_PHONE", "1")
    code = remote.make_code()
    data = remote.parse_code(code)
    assert code.startswith("VISION-") and len(data["f"]) == 64 and data["u"].startswith("https://")
    with pytest.raises(Exception):
        remote.parse_code("VISION-kaputt")


async def test_hub_attach_call_detach(monkeypatch):
    monkeypatch.setenv("VISION_ROLE", "server")
    tools.load_builtin()
    assert not tools.get("open_app").is_enabled()          # Server: PC-Werkzeuge nur über den PC
    assert tools.get("get_weather").is_enabled()           # alles andere läuft weiter
    hub, ws = remote.Hub(), FakeWS()
    spec = {"name": "open_app", "description": "öffnet", "parameters": {"type": "object"}, "risky": False}
    await hub.attach(ws, {"name": "Gaming-PC", "tools": [spec, {"name": "evil_tool"}]})
    t = tools.get("open_app")
    assert t.remote and t.is_enabled() and tools.get("evil_tool") is None   # nur erlaubte Werkzeuge
    task = asyncio.create_task(t.run({"name": "Spotify"}))
    await asyncio.sleep(0.01)
    call = ws.sent[-1]
    assert call["name"] == "open_app" and call["args"] == {"name": "Spotify"}
    hub.resolve({"type": "result", "id": call["id"], "result": "Spotify wird geöffnet."})
    assert await task == "Spotify wird geöffnet."
    await hub.detach()
    assert not tools.get("open_app").remote and not tools.get("open_app").is_enabled()


async def test_pc_off_in_prompt(monkeypatch, fake_llm):
    from vision.agent import Agent
    monkeypatch.setenv("VISION_ROLE", "server")
    f = fake_llm({"content": "ok"})
    [e async for e in Agent().run(None, "Öffne bitte mal Spotify auf meinem PC")]
    assert "gerade AUS" in f.calls[0]["messages"][0]["content"]
    assert "open_app" not in [s["function"]["name"] for s in f.calls[0]["tools"]]
