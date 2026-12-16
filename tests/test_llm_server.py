import json

import httpx
import pytest
from conftest import FakeLLM

from vision import llm


@pytest.fixture
def two_providers(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "x")
    monkeypatch.setenv("GEMINI_API_KEY", "y")
    llm.health.until.clear()
    llm.health.fails.clear()
    hits = []

    def handler(request: httpx.Request) -> httpx.Response:
        hits.append(request.url.host)
        if "groq" in request.url.host:
            return httpx.Response(429, text="rate limited", headers={"retry-after": "30"})
        chunks = [{"choices": [{"delta": {"content": "Hal"}}]}, {"choices": [{"delta": {"content": "lo"}}]},
                  {"choices": [{"delta": {}, "finish_reason": "stop"}]}]
        body = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})

    real = httpx.AsyncClient
    monkeypatch.setattr(llm.httpx, "AsyncClient",
                        lambda **kw: real(transport=httpx.MockTransport(handler), **{k: v for k, v in kw.items()}))
    return hits


async def test_failover(two_providers):
    evs = [e async for e in llm.stream_chat([{"role": "user", "content": "hi"}])]
    assert "".join(e["text"] for e in evs if e["type"] == "token") == "Hallo"
    assert evs[-1]["provider"] == "gemini"
    assert not llm.health.ok("groq:llama-3.1-8b-instant")


def test_server(monkeypatch):
    from fastapi.testclient import TestClient

    from vision.server import app
    f = FakeLLM([{"content": "Servus!"}])
    monkeypatch.setattr(llm, "stream_chat", f)
    with TestClient(app, base_url="http://127.0.0.1") as c:
        assert c.get("/api/status").json()["name"] == "Vision"
        assert c.get("/").status_code == 200
        r = c.post("/api/chat", json={"message": "Sag hallo auf bayrisch bitte"})
        events = [json.loads(line[5:]) for line in r.text.splitlines() if line.startswith("data:")]
        assert events[-1]["text"] == "Servus!"
        # DNS-Rebinding & CSRF
        assert c.get("/api/status", headers={"host": "evil.com"}).status_code == 403
        assert c.post("/api/memory", json={"text": "x"}, headers={"origin": "http://evil.com"}).status_code == 403
        assert c.post("/api/memory", json={"text": "Der Nutzer mag Tests."}).json()["ok"]


def test_provider_order(monkeypatch):
    monkeypatch.setenv("OMNIROUTE_URL", "http://127.0.0.1:20128")
    monkeypatch.setenv("GROQ_API_KEY", "x")
    names = [p.name for p in llm.providers()]
    assert names[0] == "omniroute" and names[-1] == "ollama" and "groq" in names
    assert llm.providers()[0].base_url.endswith(":20128/v1")
    monkeypatch.setenv("VISION_PREFER_LOCAL", "1")
    assert llm.providers()[0].name == "ollama"


def test_custom_order(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "x")
    monkeypatch.setenv("NVIDIA_API_KEY", "y")
    monkeypatch.setenv("VISION_PROVIDER_ORDER", "nvidia,groq")
    ps = llm.providers()
    assert [p.name for p in ps][:2] == ["nvidia", "groq"]
    assert ps[0].fast == "nvidia/nemotron-3.5-lightning-30b-a3b"


def test_phone_access_requires_token(monkeypatch):
    from fastapi.testclient import TestClient

    from vision import server
    from vision.config import settings
    monkeypatch.setattr(settings, "access_token", "geheim123")
    monkeypatch.setattr(server, "_is_local", lambda request: False)  # Anfrage kommt vom Handy
    with TestClient(server.app, base_url="https://192.168.1.20:8766") as c:
        assert c.get("/").status_code == 200                      # Oberfläche ist öffentlich
        assert c.get("/api/status").status_code == 401             # ohne Token kein Zugriff
        assert c.get("/api/status?token=falsch").status_code == 401
        assert c.get("/api/status", headers={"x-vision-token": "geheim123"}).status_code == 200
        assert c.get("/api/phone?token=geheim123").status_code == 403   # Kopplung nur am PC
        m = c.get("/manifest.webmanifest?token=geheim123").json()
        assert m["start_url"] == "/?token=geheim123"


def test_phone_cert_and_qr(tmp_path):
    from vision import phone
    paths = phone.ensure_cert()
    assert paths and open(paths[0]).read().startswith("-----BEGIN CERTIFICATE")
    assert "<svg" in phone.qr_svg("https://192.168.1.20:8766/?token=x")


def test_new_free_providers(monkeypatch):
    for k in ["ZAI_API_KEY", "SAMBANOVA_API_KEY", "COHERE_API_KEY", "HF_TOKEN"]:
        monkeypatch.setenv(k, "x")
    names = [p.name for p in llm.providers()]
    assert {"zai", "sambanova", "cohere", "huggingface"} <= set(names)
    assert "cloudflare" not in names  # ohne Account-ID nicht aktiv
    zai = next(p for p in llm.providers() if p.name == "zai")
    assert zai.vision == "glm-4.6v-flash"
