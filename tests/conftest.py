import os
import tempfile

import pytest

os.environ["VISION_HOME"] = tempfile.mkdtemp(prefix="vision-test-")
for k in list(os.environ):
    if k.endswith("_API_KEY"):
        os.environ.pop(k)

from vision import memory  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_store(tmp_path):
    memory.set_store(memory.Store(str(tmp_path / "t.db")))
    yield memory.store()


class FakeLLM:
    """Spielt vorbereitete Antworten ab statt ein echtes Modell zu fragen."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    async def __call__(self, messages, tier="fast", tools=None, **kw):
        self.calls.append({"messages": messages, "tier": tier, "tools": tools})
        msg = self.script.pop(0)
        yield {"type": "meta", "provider": "fake", "model": "fake-1"}
        if msg.get("content"):
            yield {"type": "token", "text": msg["content"]}
        yield {"type": "message", "message": {"role": "assistant", **msg}, "finish_reason": "stop"}


def call(name, args, cid="c1"):
    import json
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


@pytest.fixture
def fake_llm(monkeypatch):
    def make(*script):
        f = FakeLLM(script)
        from vision import llm
        monkeypatch.setattr(llm, "stream_chat", f)
        return f
    return make
