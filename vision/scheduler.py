"""Hintergrunddienst: Erinnerungen auslösen und optional ein tägliches Morgen-Briefing."""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any

from .memory import store

log = logging.getLogger("vision.scheduler")

Notifier = Callable[[dict[str, Any]], Awaitable[None]]
_notifiers: list[Notifier] = []


def add_notifier(fn: Notifier) -> None:
    _notifiers.append(fn)


async def notify(event: dict[str, Any]) -> None:
    for fn in list(_notifiers):
        try:
            await fn(event)
        except Exception as exc:  # noqa: BLE001
            log.warning("Benachrichtigung fehlgeschlagen: %s", exc)
    if not event.get("silent"):
        _desktop_toast(event.get("title", "Vision"), event.get("text", ""))


def _desktop_toast(title: str, text: str) -> None:
    try:
        from plyer import notification  # optional
        notification.notify(title=title, message=text[:250], app_name="Vision", timeout=10)
    except Exception:  # noqa: BLE001
        pass


def _next_due(due: float, repeat: str) -> float | None:
    dt = datetime.fromtimestamp(due)
    if repeat == "daily":
        return (dt + timedelta(days=1)).timestamp()
    if repeat == "weekly":
        return (dt + timedelta(days=7)).timestamp()
    if repeat == "weekdays":
        dt += timedelta(days=1)
        while dt.weekday() >= 5:
            dt += timedelta(days=1)
        return dt.timestamp()
    return None


async def tick() -> int:
    fired = 0
    s = store()
    for r in s.due_reminders():
        from .i18n import t
        await notify({"type": "reminder", "title": t("reminder"), "text": r["text"], "id": r["id"],
                      "call": bool(r.get("call"))})
        nxt = _next_due(r["due"], r["repeat"])
        while nxt and nxt <= datetime.now().timestamp():
            nxt = _next_due(nxt, r["repeat"])
        s.finish_reminder(r["id"], nxt)
        fired += 1
    return fired


async def _briefing_loop() -> None:
    at = os.environ.get("VISION_BRIEFING_TIME", "").strip()
    if not at:
        return
    from .agent import ask
    last = ""
    while True:
        now = datetime.now()
        if now.strftime("%H:%M") == at and last != now.strftime("%Y-%m-%d"):
            last = now.strftime("%Y-%m-%d")
            from .i18n import t
            prompt = t("briefing_prompt")
            done = [e for e in store().worklog(limit=30)
                    if e["ts"] > now.timestamp() - 86400 and e["level"] in {"report", "urgent", "approved"}]
            if done:
                prompt += "\n\n" + t("worklog_head") + "\n" + "\n".join(f"- {e['title']}: {e['text'][:300]}"
                                                                         for e in reversed(done))
            text, _ = await ask(prompt, channel="chat")
            await notify({"type": "briefing", "title": t("morning"), "text": text})
        await asyncio.sleep(20)


async def run_forever() -> None:
    asyncio.create_task(_briefing_loop())
    while True:
        try:
            await tick()
        except Exception as exc:  # noqa: BLE001
            log.error("Scheduler-Fehler: %s", exc)
        await asyncio.sleep(10)
