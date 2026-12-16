import time

from vision import instant, llm, safety, tools
from vision.tools.builtin import calculate


def test_calculate_safe():
    assert calculate("2+3*4") == "2+3*4 = 14"
    assert "= 4" in calculate("sqrt(16)")
    assert calculate("__import__('os')").startswith("Fehler")
    assert calculate("10^2").endswith("= 100")


def test_schema_from_type_hints():
    tools.load_builtin()
    s = tools.get("set_reminder").schema()["function"]
    assert s["parameters"]["required"] == ["text"]
    assert s["parameters"]["properties"]["repeat"]["enum"] == ["", "daily", "weekdays", "weekly"]
    assert tools.get("write_file").risky and tools.get("power").risky
    assert not tools.get("get_weather").risky


def test_redact():
    out = safety.redact("Karte 4111 1111 1111 1111, Key sk-abcdefghijklmnopqrstuv, Code: 123456, Tel 0791234567")
    assert "[KARTENNUMMER]" in out and "[API-KEY]" in out and "[CODE]" in out and "0791234567" in out


def test_yes_no():
    assert safety.is_yes("Ja bitte") and safety.is_yes("ok") and safety.is_yes("schick es ab")
    assert not safety.is_yes("ja aber an jemand anderen")
    assert safety.is_no("nein") and safety.is_no("abbrechen")


def test_tier_choice():
    assert llm.choose_tier("Wie spät?") == "fast"
    assert llm.choose_tier("Erkläre mir Schritt für Schritt, wie ein Transformer funktioniert") == "smart"
    assert llm.choose_tier("hi", has_images=True) == "vision"


def test_strip_think():
    text, inside = llm._strip_think("a<think>geheim", False)
    assert text == "a" and inside
    text, inside = llm._strip_think("noch</think>b", True)
    assert text == "b" and not inside


def test_instant(fresh_store):
    assert instant.try_instant("Vision, wie spät ist es?").startswith("Es ist")
    assert instant.try_instant("Welches Datum ist heute").startswith("Heute ist")
    assert "Timer" in instant.try_instant("Timer 5 Minuten")
    r = fresh_store.reminders()[0]
    assert 290 < r["due"] - time.time() < 310
    assert instant.try_instant("Erkläre mir bitte die Relativitätstheorie") is None


def test_memory(fresh_store):
    fresh_store.remember("Der Nutzer trinkt am liebsten Espresso.")
    fresh_store.remember("Der Nutzer wohnt in Zürich.")
    assert fresh_store.search("Was trinke ich gerne? Espresso")[0]["text"].startswith("Der Nutzer trinkt")
    res = fresh_store.remember("Der Nutzer trinkt am liebsten Espresso ohne Zucker.")
    assert res["updated"] and len(fresh_store.all_memories()) == 2
    assert fresh_store.forget("wohnt Zürich") == 1


def test_reminders(fresh_store):
    rid = fresh_store.add_reminder("Test", time.time() - 1, "daily")
    assert fresh_store.due_reminders()[0]["id"] == rid
    fresh_store.finish_reminder(rid, time.time() + 86400)
    assert not fresh_store.due_reminders()
    assert fresh_store.cancel_reminder(rid)


def test_word_document(tmp_path, monkeypatch):
    from vision.config import settings
    from vision.tools.office import create_word_document
    monkeypatch.setattr(settings, "file_roots", [tmp_path])
    content = "# Einleitung\nDas ist **wichtig**.\n\n- Punkt eins\n- Punkt zwei\n\n| Name | Wert |\n|---|---|\n| A | 1 |"
    out = create_word_document("Testbericht", content, open_after=False)
    out2 = create_word_document("Testbericht", "Nochmal", open_after=False)
    assert "Testbericht.docx" in out and "Testbericht (2).docx" in out2
    import docx
    d = docx.Document(str(tmp_path / "Vision" / "Testbericht.docx"))
    text = "\n".join(p.text for p in d.paragraphs)
    assert "Das ist wichtig." in text and "Punkt zwei" in text and d.tables[0].cell(1, 1).text == "1"


def test_calendar_event(fresh_store, monkeypatch):
    import vision.tools.comms as comms
    monkeypatch.setattr(comms, "settings", comms.settings)
    import subprocess
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: None)
    out = comms.add_calendar_event("Zahnarzt", "2027-03-02 14:30", 45, "Bern")
    path = out.split("Datei: ")[1]
    ics = open(path, encoding="utf-8").read()
    assert "DTSTART:20270302T143000" in ics and "DTEND:20270302T151500" in ics and "LOCATION:Bern" in ics
    assert fresh_store.reminders()[0]["text"].startswith("📅 Zahnarzt")


def test_mail_servers(monkeypatch):
    from vision.tools import comms
    monkeypatch.setattr(comms.settings, "gmail_address", "max@gmx.ch")
    assert comms._servers() == ("imap.gmx.net", "mail.gmx.net", 587)
    monkeypatch.setattr(comms.settings, "gmail_address", "max@hotmail.com")
    assert comms._servers()[1] == "smtp-mail.outlook.com"
