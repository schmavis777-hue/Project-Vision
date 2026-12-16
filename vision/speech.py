"""Sprache: Text-zu-Sprache (Edge Neural, kostenlos) und lokale Spracherkennung (faster-whisper).

Beides ist optional. Ohne die Pakete nutzt das HUD die eingebauten Browser-
Stimmen und die Browser-Spracherkennung – Vision funktioniert also auch ohne.
"""

from __future__ import annotations

import asyncio
import io
import os
import re
from typing import Any

_whisper: Any = None


def capabilities() -> dict[str, bool]:
    def has(mod: str) -> bool:
        try:
            __import__(mod)
            return True
        except ImportError:
            return False
    return {"server_tts": has("edge_tts"), "server_stt": has("faster_whisper")}


def _guess_lang(text: str) -> str:
    de = len(re.findall(r"\b(der|die|das|und|ist|nicht|ich|du|ein|eine|mit|für|auf|es|sie|wir)\b|[äöüß]",
                        text, re.I))
    en = len(re.findall(r"\b(the|and|is|not|you|with|for|on|it|they|we|this|that|are)\b", text, re.I))
    return "de" if de >= en else "en"


def _clean_for_speech(text: str) -> str:
    text = re.sub(r"```.*?```", " (Code siehe Bildschirm) ", text, flags=re.S)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[*_#>`|]+", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


async def synthesize(text: str, voice: str | None = None) -> bytes | None:
    try:
        import edge_tts
    except ImportError:
        return None
    text = _clean_for_speech(text)[:3000]
    if not text:
        return None
    if not voice:
        lang = _guess_lang(text)
        voice = os.environ.get(f"VISION_VOICE_{lang.upper()}") or (
            "de-DE-FlorianMultilingualNeural" if lang == "de" else "en-US-AndrewMultilingualNeural")
    buf = io.BytesIO()
    try:
        com = edge_tts.Communicate(text, voice, rate=os.environ.get("VISION_VOICE_RATE", "+8%"))
        async for chunk in com.stream():
            if chunk["type"] == "audio":
                buf.write(chunk["data"])
    except Exception:  # noqa: BLE001
        return None
    return buf.getvalue() or None


def _model() -> Any:
    global _whisper
    if _whisper is None:
        from faster_whisper import WhisperModel
        size = os.environ.get("VISION_WHISPER_MODEL", "small")
        _whisper = WhisperModel(size, device="auto", compute_type="int8")
    return _whisper


def transcribe_sync(audio: Any, language: str | None = None) -> str:
    """audio: Bytes einer Datei (webm/ogg/wav/mp3) oder float32-numpy-Array mit 16 kHz."""
    src = io.BytesIO(audio) if isinstance(audio, (bytes, bytearray)) else audio
    segments, _ = _model().transcribe(src, language=language or os.environ.get("VISION_STT_LANGUAGE") or None,
                                      vad_filter=True, beam_size=1)
    return " ".join(s.text.strip() for s in segments).strip()


async def transcribe(data: bytes) -> str | None:
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        return None
    return await asyncio.to_thread(transcribe_sync, data)
