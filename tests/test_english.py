import pytest
from conftest import call

from vision.config import settings


@pytest.fixture
def english(monkeypatch):
    monkeypatch.setattr(settings, "language", "en")


async def test_english_prompt_and_approval(english, fake_llm, tmp_path, monkeypatch):
    from vision.agent import Agent
    monkeypatch.setattr(settings, "file_roots", [tmp_path])
    f = fake_llm({"content": "", "tool_calls": [call("write_file", {"path": str(tmp_path / "a.txt"), "content": "x"})]})
    evs = [e async for e in Agent().run(None, "Save x to a.txt")]
    prompt = f.calls[0]["messages"][0]["content"]
    assert "You are Vision" in prompt and "Always answer in English" in prompt
    text = evs[-1]["text"]
    assert text.startswith("Shall I really do this?") and "Write file" in text and "Say **yes** or **no**" in text
    evs = [e async for e in Agent().run(evs[0]["id"], "no")]
    assert evs[-1]["text"] == "Okay, cancelled."


async def test_english_instant_and_live(english, fake_llm, monkeypatch):
    from vision import live
    from vision.agent import Agent

    async def fake_start(goal="", interval=8):
        return {"interval": 8, "goal": goal}
    monkeypatch.setattr(live.watcher, "start", fake_start)
    fake_llm()
    evs = [e async for e in Agent().run(None, "Vision, what time is it?")]
    assert evs[-1]["text"].startswith("It's ")
    evs = [e async for e in Agent().run(None, "watch my screen")]
    assert evs[-1]["text"].startswith("👁 Live mode is on")


def test_settings_api_switches_language(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from vision.server import app
    monkeypatch.setattr(settings, "language", "de")
    with TestClient(app, base_url="http://127.0.0.1") as c:
        assert '<html lang="de">' in c.get("/").text
        r = c.post("/api/settings", json={"language": "en", "provider_order": "nvidia, groq"}).json()
        assert r["ui"] == "en" and r["provider_order"] == "nvidia,groq"
        assert '<html lang="en">' in c.get("/").text
        assert c.post("/api/settings", json={"language": "fr"}).status_code == 400
