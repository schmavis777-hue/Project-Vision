"""Freihändiger Sprachmodus für den Desktop: „Vision, …“ sagen – Antwort wird gesprochen.

* Läuft komplett lokal: Mikrofon → Sprachaktivitätserkennung → faster-whisper.
* Aktivierungswort „Vision“ (tolerant gegenüber Verhörern), danach 8 s
  Folgefragen ohne Aktivierungswort.
* Mikrofon ist stumm, während Vision spricht (keine Selbstgespräche).

Benötigt: pip install "vision-assistant[voice]"
"""

from __future__ import annotations

import asyncio
import io
import logging
import os
import re
import time
from typing import Any

from . import speech
from .agent import agent

log = logging.getLogger("vision.voice")

RATE = 16000
FRAME = 480  # 30 ms
WAKE = re.compile(r"^\W*(hey |hallo |ok |okay )?(vision|visio|wisch(e)?n|fision|fission|vischen|vission|"
                  r"wision|vijon|vizion|division)\b[\s,.!?]*", re.I)
FOLLOW_UP_S = 8.0


class VoiceLoop:
    def __init__(self, on_event: Any = None, on_state: Any = None, remote: bool = False) -> None:
        import numpy as np
        import sounddevice as sd
        self.np, self.sd = np, sd
        self.speaking = False
        self.conv: str | None = None
        self.follow_until = 0.0
        self.on_event = on_event or (lambda e: None)
        self.on_state = on_state
        self.remote = remote
        self.queue: asyncio.Queue[Any] = asyncio.Queue()

    # ------------------------------------------------------------- Aufnahme
    def _capture(self, loop: asyncio.AbstractEventLoop) -> None:
        np = self.np
        noise = 0.01
        buf: list[Any] = []
        silence = 0
        voiced = 0
        with self.sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=FRAME) as stream:
            log.info("Mikrofon aktiv – sag „Vision, …“")
            while True:
                frame, _ = stream.read(FRAME)
                if self.speaking:
                    buf, silence, voiced = [], 0, 0
                    continue
                x = frame[:, 0]
                energy = float(np.sqrt(np.mean(x * x)) + 1e-9)
                is_voice = energy > max(noise * 3.0, 0.006)
                if not is_voice:
                    noise = 0.97 * noise + 0.03 * energy
                if is_voice or buf:
                    buf.append(x.copy())
                    if is_voice:
                        voiced += 1
                        silence = 0
                    else:
                        silence += 1
                    total = len(buf)
                    if silence > 27 or total > 20 * RATE // FRAME:  # 0,8 s Stille oder 20 s
                        if voiced > 12:  # > 0,36 s Sprache
                            audio = np.concatenate(buf)
                            loop.call_soon_threadsafe(self.queue.put_nowait, audio)
                        buf, silence, voiced = [], 0, 0

    # ------------------------------------------------------------- Wiedergabe
    async def _play(self, mp3: bytes) -> None:
        import av
        np = self.np
        container = av.open(io.BytesIO(mp3))
        resampler = av.AudioResampler(format="flt", layout="mono", rate=24000)
        chunks = []
        for frame in container.decode(audio=0):
            for f in resampler.resample(frame):
                chunks.append(f.to_ndarray().reshape(-1))
        if not chunks:
            return
        audio = np.concatenate(chunks)
        self.speaking = True
        try:
            await asyncio.to_thread(lambda: (self.sd.play(audio, 24000), self.sd.wait()))
        finally:
            await asyncio.sleep(0.25)
            self.speaking = False

    async def _remote_tts(self, text: str) -> bytes | None:
        import httpx

        from .remote import http_kwargs, server_token, server_url
        try:
            async with httpx.AsyncClient(timeout=60, **http_kwargs()) as c:
                r = await c.post(f"{server_url()}/api/tts", json={"text": text}, headers={"X-Vision-Token": server_token()})
            return r.content if r.status_code == 200 else None
        except Exception:  # noqa: BLE001
            return None

    async def _state(self, state: str, label: str = "") -> None:
        if self.on_state:
            await self.on_state(state, label)

    async def say(self, text: str) -> None:
        await self._state("speaking")
        mp3 = await speech.synthesize(text)
        if mp3 is None and self.remote:
            mp3 = await self._remote_tts(text)
        if mp3:
            await self._play(mp3)
        else:
            print(f"Vision: {text}")
        await self._state("idle")

    # ------------------------------------------------------------- Hauptschleife
    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        loop.run_in_executor(None, self._capture, loop)
        lang = os.environ.get("VISION_STT_LANGUAGE") or None
        await asyncio.to_thread(speech._model)  # Modell vorab laden
        print("🎙️  Sprachmodus bereit. Sag „Vision, wie wird das Wetter morgen?“")
        while True:
            audio = await self.queue.get()
            text = await asyncio.to_thread(speech.transcribe_sync, audio, lang)
            if not text:
                continue
            m = WAKE.match(text)
            if m:
                text = text[m.end():].strip()
                if not text:
                    self.follow_until = time.monotonic() + FOLLOW_UP_S
                    await self.say("Yes?" if __import__("vision.i18n", fromlist=["lang"]).lang() == "en" else "Ja?")
                    await self._state("listening")
                    continue
            elif time.monotonic() > self.follow_until:
                continue
            print(f"Du: {text}")
            self.on_event({"type": "heard", "text": text})
            await self._state("thinking")
            reply = []
            if self.remote:
                from .remote import chat_events
                stream = chat_events(self.conv, text, channel="voice")
            else:
                stream = agent.run(self.conv, text, channel="voice")
            async for ev in stream:
                if ev["type"] == "conv":
                    self.conv = ev["id"]
                elif ev["type"] in {"token"}:
                    reply.append(ev["text"])
                elif ev["type"] == "error":
                    reply.append(ev["text"])
                elif ev["type"] == "tool_start":
                    print(f"   ⚙ {ev['label']} …")
                    await self._state("tool", ev["label"])
            answer = "".join(reply).strip()
            print(f"Vision: {answer}")
            await self._state("said", f"Du: {text}\n\n{answer}"[:600])
            await self.say(answer)
            self.follow_until = time.monotonic() + FOLLOW_UP_S


async def main() -> None:
    try:
        vl = VoiceLoop()
    except ImportError:
        print("Sprachmodus braucht: pip install \"vision-assistant[voice]\"")
        return
    await vl.run()
