"""E-Mail (lesen + senden mit Bestätigung), Kalender (iCal-Link), Telegram-Nachricht an dich selbst."""

from __future__ import annotations

import email
import imaplib
import re
import smtplib
from datetime import date, datetime, timedelta, timezone
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import parseaddr
from typing import Any

import httpx

from ..config import settings
from ..safety import redact
from ..i18n import L
from . import tool


def _mail_enabled() -> bool:
    return bool(settings.gmail_address and settings.gmail_app_password)


# Bekannte Anbieter: Domain → (IMAP, SMTP, Port). Port 465 = SSL, 587 = STARTTLS.
_MAIL_SERVERS = {
    "gmail.com": ("imap.gmail.com", "smtp.gmail.com", 465),
    "googlemail.com": ("imap.gmail.com", "smtp.gmail.com", 465),
    "outlook.com": ("outlook.office365.com", "smtp-mail.outlook.com", 587),
    "hotmail.com": ("outlook.office365.com", "smtp-mail.outlook.com", 587),
    "live.com": ("outlook.office365.com", "smtp-mail.outlook.com", 587),
    "outlook.de": ("outlook.office365.com", "smtp-mail.outlook.com", 587),
    "hotmail.de": ("outlook.office365.com", "smtp-mail.outlook.com", 587),
    "hotmail.ch": ("outlook.office365.com", "smtp-mail.outlook.com", 587),
    "gmx.de": ("imap.gmx.net", "mail.gmx.net", 587), "gmx.net": ("imap.gmx.net", "mail.gmx.net", 587),
    "gmx.ch": ("imap.gmx.net", "mail.gmx.net", 587), "gmx.at": ("imap.gmx.net", "mail.gmx.net", 587),
    "web.de": ("imap.web.de", "smtp.web.de", 587),
    "bluewin.ch": ("imaps.bluewin.ch", "smtpauths.bluewin.ch", 465),
    "icloud.com": ("imap.mail.me.com", "smtp.mail.me.com", 587), "me.com": ("imap.mail.me.com", "smtp.mail.me.com", 587),
    "yahoo.com": ("imap.mail.yahoo.com", "smtp.mail.yahoo.com", 465),
    "t-online.de": ("secureimap.t-online.de", "securesmtp.t-online.de", 465),
    "proton.me": ("127.0.0.1", "127.0.0.1", 1025),  # über Proton Mail Bridge
}


def _servers() -> tuple[str, str, int]:
    domain = settings.gmail_address.rsplit("@", 1)[-1].lower()
    imap, smtp, port = _MAIL_SERVERS.get(domain, (f"imap.{domain}", f"smtp.{domain}", 587))
    if settings.imap_host:
        imap = settings.imap_host
    if settings.smtp_host:
        host, _, p = settings.smtp_host.partition(":")
        smtp, port = host, int(p or port)
    return imap, smtp, port


def _hdr(v: str | None) -> str:
    try:
        return str(make_header(decode_header(v or "")))
    except Exception:  # noqa: BLE001
        return v or ""


def _body(msg: email.message.Message, limit: int) -> str:
    part = msg
    if msg.is_multipart():
        part = next((p for p in msg.walk() if p.get_content_type() == "text/plain"), None) or \
            next((p for p in msg.walk() if p.get_content_type() == "text/html"), msg)
    payload = part.get_payload(decode=True) or b""
    text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    if part.get_content_type() == "text/html":
        text = re.sub(r"<[^>]+>", " ", text)
    return redact(re.sub(r"\s+", " ", text).strip()[:limit])


@tool(enabled=_mail_enabled)
def check_email(limit: int = 5, unread_only: bool = True, search: str = "") -> list[dict[str, str]] | str:
    """Liest die neuesten E-Mails aus dem Posteingang (Absender, Betreff, Datum, Vorschau). Gmail, Outlook, GMX, Bluewin …

    Args:
        limit: Anzahl (1-15)
        unread_only: nur ungelesene
        search: optional: nur Mails von/über diesen Begriff
    """
    imap = imaplib.IMAP4_SSL(_servers()[0])
    try:
        imap.login(settings.gmail_address, settings.gmail_app_password)
        imap.select("INBOX", readonly=True)
        crit: list[str] = ["UNSEEN"] if unread_only else ["ALL"]
        if search:
            crit = [*crit, "TEXT", f'"{search}"']
        _, data = imap.search(None, *crit)
        ids = data[0].split()[-max(1, min(int(limit), 15)):]
        out = []
        for i in reversed(ids):
            _, raw = imap.fetch(i, "(BODY.PEEK[])")
            msg = email.message_from_bytes(raw[0][1])  # type: ignore[index]
            out.append({"von": _hdr(msg.get("From")), "betreff": _hdr(msg.get("Subject")),
                        "datum": msg.get("Date", ""), "vorschau": _body(msg, 400)})
        return out or "Keine (ungelesenen) Mails."
    finally:
        try:
            imap.logout()
        except Exception:  # noqa: BLE001
            pass


def _email_summary(a: dict[str, Any]) -> str:
    att = f"\n{L('Anhang', 'Attachment')}: {a.get('attachment')}" if a.get("attachment") else ""
    return (f"{L('E-Mail senden an', 'Send e-mail to')} {a.get('to')}\n{L('Betreff', 'Subject')}: {a.get('subject')}{att}"
            f"\n\n{a.get('body', '')[:600]}")


@tool(risky=True, enabled=_mail_enabled, summary=_email_summary)
def send_email(to: str, subject: str, body: str, attachment: str = "") -> str:
    """Sendet eine E-Mail. Vision zeigt dem Nutzer vorher den Entwurf und sendet erst nach seinem „Ja“.
    Erfinde nie eine Adresse; nutze "me" für den Nutzer selbst.

    Args:
        to: Empfängeradresse oder "me"
        subject: Betreff
        body: Text
        attachment: optional: Pfad einer Datei zum Anhängen (z. B. ein gerade erstelltes Word-Dokument)
    """
    addr = settings.gmail_address if to.strip().lower() in {"me", "mich", "mir"} else parseaddr(to)[1]
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", addr or "") or re.search(r"@(example\.|test$|domain\.com)", addr):
        return "Fehler: keine gültige Empfängeradresse. Frag den Nutzer danach."
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.gmail_address, addr, subject
    msg.set_content(body)
    if attachment:
        import mimetypes
        from pathlib import Path

        from .builtin import _safe_path
        f = _safe_path(attachment)
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        maintype, subtype = ctype.split("/", 1)
        msg.add_attachment(f.read_bytes(), maintype=maintype, subtype=subtype, filename=Path(f).name)
    _, host, port = _servers()
    if port == 465:
        server: smtplib.SMTP = smtplib.SMTP_SSL(host, port, timeout=20)
    else:
        server = smtplib.SMTP(host, port, timeout=20)
        server.starttls()
    with server as s:
        s.login(settings.gmail_address, settings.gmail_app_password)
        s.send_message(msg)
    return f"Gesendet an {addr}."


# ---------------------------------------------------------------- Kalender (iCal)
def _ics_dt(value: str) -> datetime | None:
    value = value.split(":")[-1].strip()
    for fmt in ("%Y%m%dT%H%M%SZ", "%Y%m%dT%H%M%S", "%Y%m%d"):
        try:
            dt = datetime.strptime(value, fmt)
            if fmt.endswith("Z"):
                from datetime import timezone
                dt = dt.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
            return dt
        except ValueError:
            continue
    return None


@tool(enabled=lambda: bool(settings.calendar_ics))
async def calendar_events(days: int = 1, start: str = "") -> list[str] | str:
    """Zeigt Termine aus dem Kalender (heute, morgen, diese Woche …).

    Args:
        days: Anzahl Tage ab Start (1 = nur dieser Tag)
        start: Startdatum YYYY-MM-DD, leer = heute
    """
    begin = datetime.fromisoformat(start) if start else datetime.combine(date.today(), datetime.min.time())
    end = begin + timedelta(days=max(1, int(days)))
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as c:
        text = (await c.get(settings.calendar_ics)).text
    text = re.sub(r"\r?\n[ \t]", "", text)  # gefaltete Zeilen
    events = []
    for block in text.split("BEGIN:VEVENT")[1:]:
        fields: dict[str, str] = {}
        for line in block.splitlines():
            if ":" in line:
                k, _, v = line.partition(":")
                fields.setdefault(k.split(";")[0], line if k.startswith("DT") else v)
        dt = _ics_dt(fields.get("DTSTART", ""))
        if dt and begin <= dt < end:
            allday = len(fields.get("DTSTART", "").split(":")[-1].strip()) == 8
            when = f"{dt:%a %d.%m.}" + ("" if allday else f" {dt:%H:%M}")
            loc = fields.get("LOCATION", "").replace("\\,", ",")
            events.append((dt, f"{when} – {fields.get('SUMMARY', '(ohne Titel)')}" + (f" @ {loc}" if loc else "")))
    events.sort()
    return [e for _, e in events] or "Keine Termine in diesem Zeitraum."


def _ics_escape(t: str) -> str:
    return t.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _event_summary(a: dict[str, Any]) -> str:
    return (f"{L('Termin eintragen', 'Add event')}: {a.get('title')} {L('am', 'on')} {a.get('start')}"
            + (f" @ {a['location']}" if a.get("location") else ""))


@tool(summary=_event_summary)
def add_calendar_event(title: str, start: str, duration_minutes: int = 60, location: str = "",
                       notes: str = "", reminder_minutes: int = 15) -> str:
    """Trägt einen Termin in den Kalender des Nutzers ein (Outlook, Windows-Kalender, Apple, Google über Import).

    Args:
        title: Titel des Termins
        start: Beginn als "YYYY-MM-DD HH:MM" (aus dem aktuellen Datum berechnen) oder "YYYY-MM-DD" für ganztägig
        duration_minutes: Dauer in Minuten
        location: Ort
        notes: Notizen
        reminder_minutes: Erinnerung so viele Minuten vorher (0 = keine)
    """
    import os
    import subprocess
    import sys
    import uuid

    from .builtin import _parse_when
    allday = len(start.strip()) == 10
    begin = datetime.fromtimestamp(_parse_when(start))
    if allday:
        dt_start = f"DTSTART;VALUE=DATE:{begin:%Y%m%d}"
        dt_end = f"DTEND;VALUE=DATE:{begin + timedelta(days=1):%Y%m%d}"
    else:
        end = begin + timedelta(minutes=max(5, int(duration_minutes)))
        dt_start, dt_end = f"DTSTART:{begin:%Y%m%dT%H%M%S}", f"DTEND:{end:%Y%m%dT%H%M%S}"
    alarm = (f"BEGIN:VALARM\r\nACTION:DISPLAY\r\nDESCRIPTION:{_ics_escape(title)}\r\n"
             f"TRIGGER:-PT{int(reminder_minutes)}M\r\nEND:VALARM\r\n") if reminder_minutes else ""
    ics = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Vision//DE\r\nBEGIN:VEVENT\r\n"
           f"UID:{uuid.uuid4()}@vision\r\nDTSTAMP:{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}\r\n{dt_start}\r\n{dt_end}\r\n"
           f"SUMMARY:{_ics_escape(title)}\r\n"
           + (f"LOCATION:{_ics_escape(location)}\r\n" if location else "")
           + (f"DESCRIPTION:{_ics_escape(notes)}\r\n" if notes else "")
           + alarm + "END:VEVENT\r\nEND:VCALENDAR\r\n")
    folder = settings.data_dir / "termine"
    folder.mkdir(exist_ok=True)
    path = folder / f"{begin:%Y-%m-%d_%H%M}_{re.sub(r'[^A-Za-z0-9ÄÖÜäöü_-]+', '_', title)[:40]}.ics"
    path.write_text(ics, encoding="utf-8")
    # Mit der Standard-Kalender-App öffnen → ein Klick auf „Speichern“
    try:
        if sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
        opened = " Die Kalender-App ist geöffnet – bitte dort auf „Speichern“ klicken."
    except Exception:  # noqa: BLE001
        opened = ""
    # Zusätzlich als Vision-Erinnerung
    if not allday and reminder_minutes:
        from ..memory import store
        store().add_reminder(f"📅 {title}" + (f" @ {location}" if location else ""),
                             begin.timestamp() - int(reminder_minutes) * 60)
    return f"Termin erstellt: {title}, {begin:%a %d.%m.%Y %H:%M}.{opened} Datei: {path}"


# ---------------------------------------------------------------- Telegram an dich selbst
@tool(enabled=lambda: bool(settings.telegram_token and settings.telegram_chat_id))
async def send_to_phone(text: str) -> str:
    """Schickt dem Nutzer eine Nachricht aufs Handy (Telegram), z. B. eine Einkaufsliste oder einen Link.

    Args:
        text: die Nachricht
    """
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.post(f"https://api.telegram.org/bot{settings.telegram_token}/sendMessage",
                         json={"chat_id": settings.telegram_chat_id, "text": text[:4000]})
    return "Aufs Handy geschickt." if r.status_code == 200 else f"Fehler: {r.text[:200]}"


# ---------------------------------------------------------------- Anruf (Twilio)
def _calls_enabled() -> bool:
    from .. import telephony
    return telephony.configured()


@tool(enabled=_calls_enabled, summary=lambda a: f"{L('Anruf', 'Phone call')}: {a.get('message', '')[:80]}")
async def call_me(message: str) -> str:
    """Ruft den Nutzer SOFORT auf seinem Handy an und sagt ihm `message`. Nur wenn er ausdrücklich angerufen
    werden will („ruf mich an“). Für einen Anruf zu einer späteren Zeit: set_reminder mit call=true.

    Args:
        message: Was Vision am Telefon sagen soll (kurz, gesprochen)
    """
    from .. import telephony
    return await telephony.call_owner(message)
