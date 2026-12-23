import time
from datetime import datetime

import pytest
from conftest import call

from vision import missions, scheduler, team, telephony
from vision.config import settings


@pytest.mark.parametrize("text,want", [
    ("täglich 07:00", "daily 07:00"), ("jeden Morgen um 7 Uhr", "daily 07:00"), ("werktags 17:30", "weekdays 17:30"),
    ("alle 2 Stunden", "every 120"), ("stündlich", "every 60"), ("every 5 minutes", "every 15"),
    ("mo,do 09:00", "days 0,3 09:00"), ("Montags 8:15", "days 0 08:15"), ("sonntags abends", "days 6 18:00"),
    ("einmal 2026-12-24 10:00", "once 2026-12-24 10:00"), ("daily 6:45", "daily 06:45"),
])
def test_parse_schedule(text, want):
    assert missions.parse_schedule(text) == want


def test_parse_schedule_rejects_nonsense():
    with pytest.raises(ValueError):
        missions.parse_schedule("irgendwann mal")


def test_next_run():
    wed = datetime(2026, 12, 23, 12, 0).timestamp()  # Mittwoch 12:00
    assert datetime.fromtimestamp(missions.next_run("daily 07:00", wed)) == datetime(2026, 12, 24, 7, 0)
    assert datetime.fromtimestamp(missions.next_run("weekdays 08:00", datetime(2026, 12, 25, 9).timestamp())) \
        == datetime(2026, 12, 28, 8, 0)  # Freitag → Montag
    assert datetime.fromtimestamp(missions.next_run("days 0,3 09:00", wed)) == datetime(2026, 12, 24, 9, 0)
    assert missions.next_run("every 30", wed) == wed + 1800
    assert missions.next_run("once 2026-12-01 10:00", wed) is None


def test_quiet_hours(monkeypatch):
    monkeypatch.setenv("VISION_QUIET_HOURS", "22-7")
    assert missions.quiet_now(datetime(2026, 1, 1, 23))
    assert missions.quiet_now(datetime(2026, 1, 1, 3))
    assert not missions.quiet_now(datetime(2026, 1, 1, 7))
    monkeypatch.setenv("VISION_QUIET_HOURS", "13-14")
    assert missions.quiet_now(datetime(2026, 1, 1, 13, 30))


def test_split_tag():
    assert missions.split_tag("Alles ruhig.\n[STILL]") == ("Alles ruhig.", "quiet")
    assert missions.split_tag("Rechnung fällig morgen!\n[DRINGEND]") == ("Rechnung fällig morgen!", "urgent")
    assert missions.split_tag("2 neue Mails [MELDEN]") == ("2 neue Mails", "report")
    assert missions.split_tag("ohne Markierung") == ("ohne Markierung", "report")


def test_create_and_manage_via_tools(fresh_store):
    res = missions.create_mission("Mails sichten", "Mails prüfen und Wichtiges melden", "täglich 07:00")
    assert "#1" in res and "täglich 07:00" in res
    assert "Mails sichten" in missions.list_missions()[0]
    assert "pausiert" in missions.change_mission(1, "pause")
    assert not fresh_store.mission(1)["enabled"]
    missions.change_mission(1, "run_now")
    assert fresh_store.mission(1)["next_run"] <= time.time()
    assert "gelöscht" in missions.change_mission(1, "delete")
    assert "Fehler" in missions.create_mission("x", "y", "blabla")


async def test_mission_runs_and_reports(fake_llm, fresh_store, monkeypatch):
    events = []

    async def capture(ev):
        events.append(ev)
    monkeypatch.setattr(scheduler, "_notifiers", [capture])
    monkeypatch.setattr(scheduler, "_desktop_toast", lambda *a: None)
    f = fake_llm({"content": "", "tool_calls": [call("calculate", {"expression": "2+2"})]},
                 {"content": "Server läuft, 4 neue Bestellungen.\n[MELDEN]"})
    mid = fresh_store.add_mission("Shop prüfen", "Prüfe den Shop", "every 60", time.time() - 5)
    assert await missions.tick() == 1
    await missions._running[mid]
    log = fresh_store.worklog()
    assert log[0]["level"] == "report" and log[0]["text"] == "Server läuft, 4 neue Bestellungen."
    assert events[-1]["type"] == "mission" and not events[-1]["urgent"]
    sys_prompt = f.calls[0]["messages"][0]["content"]
    assert "SELBSTSTÄNDIG" in sys_prompt and "Prüfe den Shop" in f.calls[0]["messages"][-1]["content"]
    m = fresh_store.mission(mid)
    assert m["next_run"] > time.time() + 3000 and m["last_run"]
    assert all(c["id"] != f"mission-{mid}" for c in fresh_store.conversations())  # nicht in der Gesprächsliste


async def test_quiet_result_is_not_announced(fake_llm, fresh_store, monkeypatch):
    events = []

    async def capture(ev):
        events.append(ev)
    monkeypatch.setattr(scheduler, "_notifiers", [capture])
    fake_llm({"content": "Nichts Neues.\n[STILL]"})
    res = await missions.run_mission({"id": 5, "title": "Check", "task": "x", "kind": "mission"})
    assert res["level"] == "quiet" and events == []


async def test_urgent_result_calls(fake_llm, fresh_store, monkeypatch):
    calls = []

    async def fake_call(msg, conv_id=None):
        calls.append(msg)
        return "ok"
    monkeypatch.setattr(telephony, "call_owner", fake_call)
    monkeypatch.setattr(scheduler, "_notifiers", [telephony._on_event])
    monkeypatch.setattr(scheduler, "_desktop_toast", lambda *a: None)
    monkeypatch.setattr(missions, "quiet_now", lambda now=None: False)
    fake_llm({"content": "Deine Webseite ist down!\n[DRINGEND]"})
    await missions.run_mission({"id": 6, "title": "Webseite", "task": "x", "kind": "mission"})
    assert calls and "Webseite ist down" in calls[0]


async def test_risky_action_needs_yes_by_phone(fake_llm, fresh_store, monkeypatch, tmp_path):
    """Wie bei Jarvis: Auftrag will etwas tun → Vision ruft an → „ja“ → wird ausgeführt."""
    monkeypatch.setattr(settings, "file_roots", [tmp_path])
    target = tmp_path / "bericht.txt"
    for k, v in {"TWILIO_ACCOUNT_SID": "AC1", "TWILIO_AUTH_TOKEN": "tok", "TWILIO_NUMBER": "+41445550000",
                 "VISION_CALL_OWNER": "+41791234567", "VISION_PUBLIC_URL": "https://x.example",
                 "VISION_CALL_TTS": "twilio"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(missions, "quiet_now", lambda now=None: False)
    monkeypatch.setattr(telephony, "_running", True)
    sent = []

    async def fake_twilio(method, path, data=None, params=None):
        sent.append(data)
        return {"sid": "CA77"}
    monkeypatch.setattr(telephony, "_twilio", fake_twilio)
    monkeypatch.setattr(scheduler, "_notifiers", [])
    monkeypatch.setattr(scheduler, "_desktop_toast", lambda *a: None)
    fake_llm({"content": "", "tool_calls": [call("write_file", {"path": str(target), "content": "Bericht"})]},
             {"content": "Bericht gespeichert.\n[MELDEN]"})
    res = await missions.run_mission({"id": 7, "title": "Tagesbericht", "task": "Bericht schreiben", "kind": "mission"})
    assert res["level"] == "approval" and not target.exists()
    assert sent[0]["Url"].startswith("https://x.example/voice/outbound?m=")

    from fastapi.testclient import TestClient
    client = TestClient(telephony.voice_app)
    path = sent[0]["Url"][len("https://x.example"):]

    def post(p, d):
        return client.post(p, data=d, headers={"X-Twilio-Signature": telephony.signature("https://x.example" + p, d, "tok")})
    r = post(path, {"CallSid": "CA77"})
    assert "brauche ich dein Okay" in r.text and "Tagesbericht" in r.text
    r = post("/voice/turn", {"CallSid": "CA77", "SpeechResult": "Ja"})
    assert target.read_text() == "Bericht" and "Bericht gespeichert" in r.text


async def test_approval_from_hud(fake_llm, fresh_store, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "file_roots", [tmp_path])
    monkeypatch.setattr(scheduler, "_notifiers", [])
    monkeypatch.setattr(scheduler, "_desktop_toast", lambda *a: None)
    monkeypatch.delenv("TWILIO_ACCOUNT_SID", raising=False)
    target = tmp_path / "a.txt"
    fake_llm({"content": "", "tool_calls": [call("write_file", {"path": str(target), "content": "x"})]},
             {"content": "Erledigt.\n[MELDEN]"})
    res = await missions.run_mission({"id": 8, "title": "Datei", "task": "schreib", "kind": "mission"})
    eid = res["id"]
    from fastapi.testclient import TestClient

    from vision.server import app
    with TestClient(app, base_url="http://127.0.0.1") as c:
        d = c.get("/api/missions").json()
        assert [w["id"] for w in d["waiting"]] == [eid]
        assert {"recherche", "post", "schreiber", "analyst"} <= {x["name"] for x in d["team"]}
        r = c.post(f"/api/approvals/{eid}", json={"yes": True}).json()
    assert r["result"] == "Erledigt." and target.read_text() == "x"
    assert fresh_store.work_entry(eid)["level"] == "approved"
    assert "gibt es nicht" in await missions.answer_approval(eid, True)


async def test_specialist_shares_memory_and_cannot_do_risky(fake_llm, fresh_store, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "file_roots", [tmp_path])
    fresh_store.remember("Der Nutzer heisst Mavis und wohnt in Zürich", kind="manual")
    f = fake_llm({"content": "", "tool_calls": [call("send_email", {"to": "a@b.ch", "subject": "x", "body": "y"}),
                                                call("recall", {"query": "Mavis"})]},
                 {"content": "Entwurf fertig: …"})
    out = await team.run_specialist("post", "Entwirf eine Antwort an Lea wegen Mavis")
    assert out == "Entwurf fertig: …"
    assert "Mavis" in f.calls[0]["messages"][0]["content"]  # gemeinsames Gedächtnis
    tool_names = {s["function"]["name"] for s in f.calls[0]["tools"]}
    assert "send_email" not in tool_names and "recall" in tool_names
    tool_msgs = [m for m in f.calls[1]["messages"] if m["role"] == "tool"]
    assert "darfst du nicht" in tool_msgs[0]["content"]


async def test_delegate_tool_and_custom_agent(fake_llm, fresh_store, monkeypatch):
    from vision.config import HOME
    (HOME / "agents").mkdir(parents=True, exist_ok=True)
    (HOME / "agents" / "youtube.md").write_text(
        "---\nbeschreibung: Kümmert sich um YouTube-Kommentare\nwerkzeuge: web_search, recall\nmodell: smart\n---\n"
        "Du bist der Community-Manager.", encoding="utf-8")
    try:
        assert team.team()["youtube"].tier == "smart"
        f = fake_llm({"content": "", "tool_calls": [call("delegate", {"agent": "youtube", "task": "Antworte auf Kommentare"})]},
                     {"content": "3 Antworten entworfen."},  # Spezialist
                     {"content": "Dein YouTube-Agent hat 3 Antworten entworfen."})
        from vision.agent import Agent
        evs = [e async for e in Agent().run(None, "Kümmere dich um meine YouTube-Kommentare")]
        assert evs[-1]["text"].startswith("Dein YouTube-Agent")
        assert "Community-Manager" in f.calls[1]["messages"][0]["content"]
        assert f.calls[1]["tier"] == "smart"
    finally:
        (HOME / "agents" / "youtube.md").unlink()


def test_heartbeat_mission(fresh_store, monkeypatch):
    monkeypatch.setenv("VISION_HEARTBEAT_MINUTES", "30")
    missions.ensure_heartbeat()
    hb = [m for m in fresh_store.missions() if m["kind"] == "heartbeat"]
    assert len(hb) == 1 and hb[0]["schedule"] == "every 30"
    missions.ensure_heartbeat()
    assert len([m for m in fresh_store.missions() if m["kind"] == "heartbeat"]) == 1
    assert "E-Mails" in missions._mission_prompt(hb[0])
    monkeypatch.setenv("VISION_HEARTBEAT_MINUTES", "0")
    missions.ensure_heartbeat()
    assert not fresh_store.mission(hb[0]["id"])["enabled"]
