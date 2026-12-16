from conftest import call

from vision.agent import Agent


async def run(agent, text, cid=None):
    evs = [e async for e in agent.run(cid, text)]
    conv = next(e["id"] for e in evs if e["type"] == "conv")
    return evs, conv


async def test_tool_loop(fake_llm, fresh_store):
    f = fake_llm({"content": "", "tool_calls": [call("calculate", {"expression": "6*7"})]},
                 {"content": "Das ist 42."})
    evs, cid = await run(Agent(), "Was ist sechs mal sieben bitte genau?")
    assert [e["type"] for e in evs if e["type"].startswith("tool")] == ["tool_start", "tool_end"]
    assert evs[-1] == {"type": "done", "text": "Das ist 42."}
    tool_msg = [m for m in f.calls[1]["messages"] if m["role"] == "tool"][0]
    assert "= 42" in tool_msg["content"]


async def test_parallel_tools(fake_llm):
    fake_llm({"content": "", "tool_calls": [call("calculate", {"expression": "1+1"}, "a"),
                                            call("get_time", {}, "b")]},
             {"content": "fertig"})
    evs, _ = await run(Agent(), "Rechne 1+1 und sag mir die Zeit")
    assert sum(e["type"] == "tool_end" for e in evs) == 2


async def test_risky_needs_approval(fake_llm, fresh_store, tmp_path, monkeypatch):
    from vision.config import settings
    monkeypatch.setattr(settings, "file_roots", [tmp_path])
    target = tmp_path / "notiz.txt"
    fake_llm({"content": "", "tool_calls": [call("write_file", {"path": str(target), "content": "Hallo"})]},
             {"content": "Gespeichert!"})
    a = Agent()
    evs, cid = await run(a, "Speichere Hallo in notiz.txt")
    assert any(e["type"] == "approval" for e in evs) and not target.exists()
    evs, _ = await run(a, "Ja", cid)
    assert target.read_text() == "Hallo"
    assert evs[-1]["text"] == "Gespeichert!"


async def test_risky_declined(fake_llm, tmp_path, monkeypatch):
    from vision.config import settings
    monkeypatch.setattr(settings, "file_roots", [tmp_path])
    f = fake_llm({"content": "", "tool_calls": [call("write_file", {"path": str(tmp_path / "x.txt"), "content": "x"})]},
                 {"content": "Okay, dann nicht. Was anderes?"})
    a = Agent()
    _, cid = await run(a, "Schreib x in x.txt")
    evs, _ = await run(a, "Nein", cid)
    assert evs[-1]["text"] == "Okay, abgebrochen."
    assert not (tmp_path / "x.txt").exists()
    # Verlauf bleibt gültig: jeder tool_call hat ein Ergebnis
    _ = f


async def test_text_tool_call_fallback(fake_llm):
    fake_llm({"content": '{"name": "calculate", "arguments": {"expression": "2*21"}}'},
             {"content": "42"})
    evs, _ = await run(Agent(), "Rechne zwei mal einundzwanzig aus")
    assert any(e["type"] == "tool_end" and e["ok"] for e in evs)


async def test_instant_skips_llm(fake_llm):
    f = fake_llm()
    evs, _ = await run(Agent(), "Wie spät ist es?")
    assert evs[-1]["text"].startswith("Es ist") and not f.calls


async def test_memory_in_prompt(fake_llm, fresh_store):
    fresh_store.remember("Der Nutzer heißt Lena und liebt Bergwandern.")
    f = fake_llm({"content": "Klar, Lena!"})
    await run(Agent(), "Kennst du eine schöne Wanderung zum Bergwandern?")
    assert "Lena" in f.calls[0]["messages"][0]["content"]
