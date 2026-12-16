import json

import pytest

from vision import live, llm, scheduler


@pytest.fixture
def watcher(monkeypatch):
    frames = iter([[0] * 576, [0] * 576, [200] * 576, [200] * 576, [10] * 576, [90] * 576])
    w = live.LiveWatcher(thumb=lambda: next(frames), capture=lambda: "AAAA")
    w.on = True
    events = []

    async def capture(ev):
        events.append(ev)
    monkeypatch.setattr(scheduler, "_notifiers", [capture])
    monkeypatch.setattr(scheduler, "_desktop_toast", lambda *a: None)
    answers = []

    async def fake_complete(msgs, **kw):
        assert kw["tier"] == "vision"
        assert msgs[0]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
        return answers.pop(0)
    monkeypatch.setattr(llm, "complete", fake_complete)
    return w, events, answers


async def test_only_reports_when_useful(watcher):
    w, events, answers = watcher
    answers += [
        json.dumps({"zusammenfassung": "VS Code mit Python-Datei", "melden": False, "nachricht": ""}),
        json.dumps({"zusammenfassung": "Terminal zeigt einen Traceback", "melden": True,
                    "nachricht": "Im Terminal steht ein KeyError in Zeile 42: der Schlüssel 'name' fehlt."}),
        json.dumps({"zusammenfassung": "Gleicher Fehler", "melden": True,
                    "nachricht": "Im Terminal steht immer noch der KeyError in Zeile 42, Schlüssel 'name' fehlt."}),
    ]
    t = 1000.0
    assert await w.tick(t) is None                 # erstes Bild: analysiert, nichts zu melden
    assert await w.tick(t + 8) is None             # Bildschirm unverändert → kein KI-Aufruf
    assert len(w.calls) == 1
    hint = await w.tick(t + 16)                    # Bildschirm geändert → Hinweis
    assert "KeyError" in hint and events[-1]["type"] == "live"
    assert await w.tick(t + 24) is None            # unverändert
    assert await w.tick(t + 32) is None            # geändert, aber gleicher Hinweis → nicht wiederholen
    assert len([e for e in events if e["type"] == "live"]) == 1
    assert "Traceback" in w.summary or "Fehler" in w.summary


async def test_context_line_for_agent(watcher):
    w, _, answers = watcher
    answers.append(json.dumps({"zusammenfassung": "Schachbrett, Weiß am Zug", "melden": False}))
    await w.tick()
    assert "Schachbrett" in w.context_line()
    w.on = False
    assert w.context_line() == ""


async def test_call_limit(watcher, monkeypatch):
    w, _, answers = watcher
    monkeypatch.setattr(live, "MAX_CALLS_PER_HOUR", 1)
    answers.append(json.dumps({"melden": False}))
    await w.tick(1000)
    assert await w.tick(1016) is None and len(w.calls) == 1   # Limit erreicht, kein zweiter Aufruf


async def test_cloud_forbidden_without_local_model(monkeypatch):
    monkeypatch.setenv("VISION_SCREEN_CLOUD", "0")
    w = live.LiveWatcher(thumb=lambda: [0] * 576)
    with pytest.raises(RuntimeError):
        await w.start()


async def test_voice_command(monkeypatch, fake_llm):
    from vision.agent import Agent
    started = {}

    async def fake_start(goal="", interval=8):
        started["yes"] = True
        return {"interval": 8, "goal": goal}
    monkeypatch.setattr(live.watcher, "start", fake_start)
    f = fake_llm()
    evs = [e async for e in Agent().run(None, "Vision, schau mit")]
    assert started and "Live-Modus ist an" in evs[-1]["text"] and not f.calls
