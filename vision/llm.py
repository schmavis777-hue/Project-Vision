"""Eingebauter Multi-Provider-Router – ersetzt OmniRoute komplett.

* Erkennt automatisch jeden Anbieter, für den ein API-Key existiert
  (Groq, Gemini, OpenRouter, NVIDIA, Mistral, OpenAI, Anthropic, eigener
  Endpunkt) plus Ollama lokal.
* Zwei Stufen: ``fast`` für Alltagsfragen, ``smart`` für schwierige Aufgaben,
  ``vision`` für Bilder/Bildschirm. Die Stufe wird pro Anfrage gewählt.
* Automatisches Failover: Rate-Limit, Timeout oder Ausfall → nächster Anbieter,
  der ausgefallene pausiert mit wachsender Wartezeit (Circuit Breaker).
* Streaming mit Werkzeugaufrufen über die OpenAI-kompatible Schnittstelle,
  die alle genannten Anbieter sprechen.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

import httpx

from .config import settings

log = logging.getLogger("vision.llm")


@dataclass
class Provider:
    name: str
    base_url: str
    key_env: str | None
    fast: str
    smart: str
    vision: str | None = None
    local: bool = False
    extra_headers: dict[str, str] = field(default_factory=dict)

    @property
    def api_key(self) -> str:
        return os.environ.get(self.key_env, "").strip() if self.key_env else ""

    @property
    def available(self) -> bool:
        return self.local or bool(self.api_key)


# Reihenfolge = Priorität. Modellnamen lassen sich pro Anbieter mit
# <NAME>_FAST_MODEL / <NAME>_SMART_MODEL / <NAME>_VISION_MODEL überschreiben.
CATALOG: list[Provider] = [
    Provider("groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY",
             "llama-3.1-8b-instant", "openai/gpt-oss-120b",
             "meta-llama/llama-4-scout-17b-16e-instruct"),
    Provider("gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY",
             # „-latest“-Aliase zeigen immer auf das aktuelle kostenlose Flash-Modell
             "gemini-flash-lite-latest", "gemini-flash-latest", "gemini-flash-latest"),
    Provider("anthropic", "https://api.anthropic.com/v1", "ANTHROPIC_API_KEY",
             "claude-haiku-5-5", "claude-sonnet-5-5", "claude-sonnet-5-5"),
    Provider("openai", "https://api.openai.com/v1", "OPENAI_API_KEY",
             "gpt-4.1-mini", "gpt-4.1", "gpt-4.1-mini"),
    Provider("mistral", "https://api.mistral.ai/v1", "MISTRAL_API_KEY",
             "mistral-small-latest", "mistral-large-latest", "pixtral-12b-latest"),
    # Nemotron 3.5 Lightning (30B, 3B aktiv): schnell und stark bei Werkzeugen – wie in OpenUltron
    Provider("nvidia", "https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY",
             "nvidia/nemotron-3.5-lightning-30b-a3b", "nvidia/nemotron-3.5-lightning-30b-a3b",
             "meta/llama-3.2-11b-vision-instruct"),
    Provider("openrouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY",
             "meta-llama/llama-3.3-70b-instruct:free", "deepseek/deepseek-chat-v3-0324:free",
             "qwen/qwen2.5-vl-72b-instruct:free",
             extra_headers={"HTTP-Referer": "https://github.com/vision-assistant", "X-Title": "Vision"}),
    # Z.ai: GLM-4.7-Flash & Co. dauerhaft kostenlos (inkl. Bildmodell GLM-4.6V-Flash)
    Provider("zai", "https://api.z.ai/api/paas/v4", "ZAI_API_KEY",
             "glm-4.5-flash", "glm-4.7-flash", "glm-4.6v-flash"),
    # SambaNova: sehr schnelle offene Modelle (DeepSeek, Llama) auf eigenen Chips
    Provider("sambanova", "https://api.sambanova.ai/v1", "SAMBANOVA_API_KEY",
             "Meta-Llama-3.3-70B-Instruct", "DeepSeek-V3.1"),
    # Cloudflare Workers AI: 10'000 Neurons pro Tag gratis, braucht zusätzlich die Account-ID
    Provider("cloudflare",
             f"https://api.cloudflare.com/client/v4/accounts/{os.environ.get('CLOUDFLARE_ACCOUNT_ID', '').strip()}/ai/v1"
             if os.environ.get("CLOUDFLARE_ACCOUNT_ID") else "",
             "CLOUDFLARE_API_TOKEN", "@cf/meta/llama-3.3-70b-instruct-fp8-fast", "@cf/openai/gpt-oss-120b",
             "@cf/meta/llama-4-scout-17b-16e-instruct"),
    # Cohere: Trial-Key gratis (1000 Aufrufe/Monat) – gut als Reserve
    Provider("cohere", "https://api.cohere.ai/compatibility/v1", "COHERE_API_KEY",
             "command-r7b-12-2024", "command-a-03-2025"),
    # Hugging Face: ein Token für viele Anbieter, kleines Gratis-Guthaben pro Monat
    Provider("huggingface", "https://router.huggingface.co/v1", "HF_TOKEN",
             "openai/gpt-oss-20b:cheapest", "openai/gpt-oss-120b:cheapest"),
    Provider("custom", os.environ.get("CUSTOM_BASE_URL", "").rstrip("/"), "CUSTOM_API_KEY",
             os.environ.get("CUSTOM_MODEL", ""), os.environ.get("CUSTOM_MODEL", ""),
             os.environ.get("CUSTOM_VISION_MODEL") or None),
]


def _omniroute() -> Provider | None:
    """OmniRoute (lokaler Router aus OpenUltron) – aktiv, sobald OMNIROUTE_URL gesetzt ist."""
    url = os.environ.get("OMNIROUTE_URL", "").strip().rstrip("/")
    if not url:
        return None
    if not url.endswith("/v1"):
        url += "/v1"
    model = os.environ.get("OMNIROUTE_MODEL", "auto")  # „auto“ = OmniRoutes schlüsselfreie Route
    p = Provider("omniroute", url, "OMNIROUTE_API_KEY", model,
                 os.environ.get("OMNIROUTE_SMART_MODEL", model),
                 os.environ.get("OMNIROUTE_VISION_MODEL") or None, local=True)
    return p


def _ollama() -> Provider:
    return Provider("ollama", settings.ollama_url + "/v1", None,
                    settings.ollama_model, settings.ollama_model,
                    settings.ollama_vision_model or None, local=True)


def _apply_overrides(p: Provider) -> Provider:
    up = p.name.upper()
    p.fast = os.environ.get(f"{up}_FAST_MODEL", p.fast)
    p.smart = os.environ.get(f"{up}_SMART_MODEL", p.smart)
    p.vision = os.environ.get(f"{up}_VISION_MODEL", p.vision or "") or None
    return p


def providers() -> list[Provider]:
    found = [_apply_overrides(p) for p in CATALOG if p.available and p.base_url and p.fast]
    # Eigene Reihenfolge, z. B. VISION_PROVIDER_ORDER=nvidia,groq,gemini
    order = [x.strip().lower() for x in os.environ.get("VISION_PROVIDER_ORDER", "").split(",") if x.strip()]
    if order:
        found.sort(key=lambda p: order.index(p.name) if p.name in order else len(order))
    omni = _omniroute()
    if omni:
        found.insert(0, omni)  # bewusst eingerichtet → zuerst
    local = _ollama()
    if os.environ.get("VISION_PREFER_LOCAL", "").lower() in {"1", "true", "yes", "ja"}:
        return [local, *found]
    return [*found, local]


# ----------------------------------------------------------------------------
# Schwierigkeit einschätzen → Modellstufe
# ----------------------------------------------------------------------------

_HARD = re.compile(
    r"\b(erkl[äa]r|analysier|vergleich|begr[üu]nd|warum|plan(e|ung)?|strategie|schreib|entwirf|"
    r"programmier|code|debug|refactor|berechne|beweis|zusammenfass|recherch|schritt f[üu]r schritt|"
    r"explain|analy[sz]e|compare|why|plan|strategy|write|draft|implement|debug|prove|summari[sz]e|"
    r"research|step by step|denk (genau|gründlich)|think (hard|carefully))", re.I)


def choose_tier(text: str, has_images: bool = False) -> str:
    """Billige Heuristik, ~0 ms. Grenzfälle gehen an das schnelle Modell;
    der Agent eskaliert selbst, wenn es scheitert."""
    if has_images:
        return "vision"
    score = 0
    words = len(text.split())
    score += 2 if words > 60 else 1 if words > 25 else 0
    score += 2 if _HARD.search(text) else 0
    score += 1 if text.count("?") > 1 else 0
    score += 1 if "```" in text or "\n" in text.strip() else 0
    return "smart" if score >= 2 else "fast"


# ----------------------------------------------------------------------------
# Circuit Breaker
# ----------------------------------------------------------------------------

class _Health:
    def __init__(self) -> None:
        self.until: dict[str, float] = {}
        self.fails: dict[str, int] = {}

    def ok(self, key: str) -> bool:
        return time.monotonic() >= self.until.get(key, 0)

    def fail(self, key: str, retry_after: float | None = None) -> None:
        n = self.fails.get(key, 0) + 1
        self.fails[key] = n
        wait = retry_after if retry_after else min(15 * 2 ** (n - 1), 600)
        self.until[key] = time.monotonic() + wait
        log.warning("%s pausiert für %.0fs", key, wait)

    def success(self, key: str) -> None:
        self.fails.pop(key, None)
        self.until.pop(key, None)

    def snapshot(self) -> dict[str, float]:
        now = time.monotonic()
        return {k: round(v - now) for k, v in self.until.items() if v > now}


health = _Health()


class LLMError(RuntimeError):
    pass


def _candidates(tier: str) -> list[tuple[Provider, str]]:
    out: list[tuple[Provider, str]] = []
    override = {"fast": settings.fast_model, "smart": settings.smart_model,
                "vision": settings.vision_model}.get(tier)
    for p in providers():
        if tier == "vision":
            model = p.vision
            if not model:
                continue
        else:
            model = p.smart if tier == "smart" else p.fast
        if override and "/" in override and override.split("/", 1)[0] == p.name:
            model = override.split("/", 1)[1]
        out.append((p, model))
    # Smart-Stufe: wenn alle Smart-Modelle ausfallen, fallen wir auf Fast zurück.
    if tier == "smart":
        out += [(p, p.fast) for p in providers() if p.fast != p.smart]
    return out


def _clean_messages(messages: list[dict[str, Any]], provider: Provider) -> list[dict[str, Any]]:
    """Kleine Kompatibilitätskorrekturen zwischen Anbietern."""
    out = []
    for m in messages:
        m = dict(m)
        if m.get("role") == "assistant" and m.get("tool_calls") and m.get("content") is None:
            m["content"] = ""
        out.append(m)
    return out


async def stream_chat(
    messages: list[dict[str, Any]],
    *,
    tier: str = "fast",
    tools: list[dict[str, Any]] | None = None,
    temperature: float = 0.4,
    max_tokens: int = 2048,
) -> AsyncIterator[dict[str, Any]]:
    """Liefert Events: {"type":"token","text"}, {"type":"meta","provider","model"} und
    zuletzt {"type":"message","message":{...},"finish_reason"}.

    Failover passiert nur, solange noch kein Token ausgegeben wurde – der
    Nutzer sieht also nie eine halbe Antwort von zwei Modellen.
    """
    tried: list[str] = []
    cands = _candidates(tier)

    def ready(p: Provider, m: str) -> bool:
        k = f"{p.name}:{m}"
        return health.ok(k) and not (tools and not health.ok(k + ":tools"))

    # Sind alle pausiert, trotzdem versuchen – besser als gar keine Antwort.
    usable = [c for c in cands if ready(*c)] or cands
    for provider, model in usable:
        key = f"{provider.name}:{model}"
        if key in tried:
            continue
        tried.append(key)
        body: dict[str, Any] = {
            "model": model,
            "messages": _clean_messages(messages, provider),
            "stream": True,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        headers = {"Content-Type": "application/json", **provider.extra_headers}
        if provider.api_key:
            headers["Authorization"] = f"Bearer {provider.api_key}"
        timeout = httpx.Timeout(connect=4.0, read=90.0 if provider.local else 45.0, write=20.0, pool=5.0)
        emitted = False
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream("POST", f"{provider.base_url}/chat/completions",
                                         headers=headers, json=body) as resp:
                    if resp.status_code != 200:
                        text = (await resp.aread()).decode(errors="replace")[:300]
                        retry = resp.headers.get("retry-after")
                        retry_s = float(retry) if retry and retry.replace(".", "").isdigit() else None
                        if resp.status_code == 400 and tools and "tool" in text.lower():
                            # Modell kann keine Werkzeuge → ohne Werkzeuge wiederholen
                            log.info("%s unterstützt keine Tools, nächster Anbieter", key)
                            health.fail(key + ":tools", 3600)
                        elif resp.status_code in (401, 403):
                            health.fail(key, 3600)
                        else:
                            health.fail(key, retry_s)
                        log.warning("%s → HTTP %s: %s", key, resp.status_code, text)
                        continue
                    yield {"type": "meta", "provider": provider.name, "model": model}
                    content: list[str] = []
                    calls: dict[int, dict[str, Any]] = {}
                    finish = None
                    in_think = False
                    async for line in resp.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        choices = chunk.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta") or {}
                        finish = choices[0].get("finish_reason") or finish
                        piece = delta.get("content")
                        if piece:
                            # <think>…</think> von Reasoning-Modellen ausblenden
                            visible, in_think = _strip_think(piece, in_think)
                            content.append(piece)
                            if visible:
                                emitted = True
                                yield {"type": "token", "text": visible}
                        for tc in delta.get("tool_calls") or []:
                            idx = tc.get("index")
                            if idx is None:  # z. B. Gemini liefert keinen Index
                                idx = len(calls) if tc.get("id") else max(calls, default=0)
                            slot = calls.setdefault(idx, {"id": "", "type": "function",
                                                          "function": {"name": "", "arguments": ""}})
                            if tc.get("id"):
                                slot["id"] = tc["id"]
                            fn = tc.get("function") or {}
                            if fn.get("name"):
                                slot["function"]["name"] += fn["name"]
                            if fn.get("arguments"):
                                slot["function"]["arguments"] += fn["arguments"]
            health.success(key)
            full = re.sub(r"<think>.*?</think>", "", "".join(content), flags=re.S).strip()
            msg: dict[str, Any] = {"role": "assistant", "content": full}
            if calls:
                msg["tool_calls"] = [
                    {**c, "id": c["id"] or f"call_{i}"} for i, c in sorted(calls.items())
                ]
            yield {"type": "message", "message": msg, "finish_reason": finish,
                   "provider": provider.name, "model": model}
            return
        except (httpx.HTTPError, asyncio.TimeoutError) as exc:
            health.fail(key)
            log.warning("%s nicht erreichbar: %s", key, exc)
            if emitted:
                raise LLMError(f"Verbindung zu {provider.name} abgebrochen") from exc
            continue
    from .i18n import t
    raise LLMError(t("no_model"))


def _strip_think(piece: str, in_think: bool) -> tuple[str, bool]:
    out = []
    i = 0
    while i < len(piece):
        if in_think:
            end = piece.find("</think>", i)
            if end == -1:
                return "".join(out), True
            i, in_think = end + 8, False
        else:
            start = piece.find("<think>", i)
            if start == -1:
                out.append(piece[i:])
                break
            out.append(piece[i:start])
            i, in_think = start + 7, True
    return "".join(out), in_think


async def complete(messages: list[dict[str, Any]], *, tier: str = "fast",
                   max_tokens: int = 800, temperature: float = 0.2) -> str:
    """Nicht-streamende Kurzform für interne Aufgaben (Zusammenfassen, Fakten)."""
    async for ev in stream_chat(messages, tier=tier, max_tokens=max_tokens, temperature=temperature):
        if ev["type"] == "message":
            return ev["message"].get("content") or ""
    return ""


def status() -> dict[str, Any]:
    return {
        "providers": [
            {"name": p.name, "fast": p.fast, "smart": p.smart, "vision": p.vision, "local": p.local}
            for p in providers()
        ],
        "paused": health.snapshot(),
    }
