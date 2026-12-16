"""Telegram-Bot ohne Zusatzpaket (Long-Polling mit httpx).

Nur DEIN Chat wird beantwortet (TELEGRAM_CHAT_ID). Ist die ID noch nicht
gesetzt, antwortet der Bot auf /start mit deiner ID, damit du sie eintragen kannst.
Sprachnachrichten werden lokal transkribiert (falls faster-whisper installiert ist)
und auf Wunsch als Sprachnachricht beantwortet.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from . import scheduler, speech
from .agent import ask
from .config import settings

log = logging.getLogger("vision.telegram")


async def run_bot() -> None:
    api = f"https://api.telegram.org/bot{settings.telegram_token}"
    file_api = f"https://api.telegram.org/file/bot{settings.telegram_token}"
    conv: dict[str, str] = {}
    offset = 0

    async with httpx.AsyncClient(timeout=httpx.Timeout(40, connect=10)) as c:

        async def send(chat: Any, text: str) -> None:
            for i in range(0, len(text), 4000):
                await c.post(f"{api}/sendMessage", json={"chat_id": chat, "text": text[i:i + 4000]})

        async def push(event: dict[str, Any]) -> None:
            if event.get("silent") or event.get("type") in {"live", "state"}:
                return  # Live-Hinweise gehören auf den PC, nicht aufs Handy
            if settings.telegram_chat_id:
                await send(settings.telegram_chat_id, f"🔔 {event.get('title', '')}: {event.get('text', '')}")

        scheduler.add_notifier(push)
        log.info("Telegram-Bot läuft")
        while True:
            try:
                r = await c.get(f"{api}/getUpdates", params={"timeout": 30, "offset": offset})
                updates = r.json().get("result", [])
            except Exception as exc:  # noqa: BLE001
                log.warning("Telegram: %s", exc)
                await asyncio.sleep(5)
                continue
            for u in updates:
                offset = u["update_id"] + 1
                msg = u.get("message") or {}
                chat = str((msg.get("chat") or {}).get("id", ""))
                if not chat:
                    continue
                if not settings.telegram_chat_id:
                    await send(chat, f"Deine Chat-ID ist {chat}. Trage TELEGRAM_CHAT_ID={chat} in ~/.vision/.env "
                                     "ein und starte Vision neu.")
                    continue
                if chat != settings.telegram_chat_id:
                    continue  # fremde Chats ignorieren
                text = msg.get("text", "")
                voice_in = False
                if msg.get("voice"):
                    voice_in = True
                    fid = msg["voice"]["file_id"]
                    info = (await c.get(f"{api}/getFile", params={"file_id": fid})).json()["result"]
                    audio = (await c.get(f"{file_api}/{info['file_path']}")).content
                    text = await speech.transcribe(audio) or ""
                    if not text:
                        await send(chat, "Sprachnachrichten brauchen: pip install 'vision-assistant[voice]'")
                        continue
                if text.strip() == "/new":
                    conv.pop(chat, None)
                    await send(chat, "Neues Gespräch.")
                    continue
                if not text.strip() or text.startswith("/start"):
                    continue
                await c.post(f"{api}/sendChatAction", json={"chat_id": chat, "action": "typing"})
                reply, cid = await ask(text, conv.get(chat), channel="voice" if voice_in else "chat")
                conv[chat] = cid
                if voice_in:
                    audio = await speech.synthesize(reply)
                    if audio:
                        await c.post(f"{api}/sendAudio", data={"chat_id": chat, "title": "Vision"},
                                     files={"audio": ("vision.mp3", audio, "audio/mpeg")})
                        continue
                await send(chat, reply or "…")
