"""Sprache der Oberfläche und der Antworten: Deutsch oder Englisch.

VISION_LANGUAGE = de | en | auto
* de   – Oberfläche Deutsch, Vision antwortet immer auf Deutsch
* en   – interface in English, Vision always answers in English
* auto – Oberfläche Deutsch, Vision antwortet in der Sprache, in der du schreibst
"""

from __future__ import annotations

from .config import settings

STRINGS: dict[str, dict[str, str]] = {
    # ---------------------------------------------------------------- Agent
    "persona": {
        "de": "Du bist {name}, ein persönlicher KI-Assistent auf dem PC des Nutzers. Du bist klug, warmherzig, direkt "
              "und hast trockenen Humor. Du handelst selbstständig mit deinen Werkzeugen, statt nur zu erklären, wie "
              "man etwas macht.",
        "en": "You are {name}, a personal AI assistant running on the user's PC. You are smart, warm, direct and have "
              "a dry sense of humour. You act on your own with your tools instead of just explaining how to do things.",
    },
    "now": {"de": "Jetzt: {when}.", "en": "Now: {when}."},
    "user_name": {"de": "Der Nutzer heißt {v}.", "en": "The user's name is {v}."},
    "home_city": {"de": "Wohnort des Nutzers: {v}.", "en": "The user lives in {v}."},
    "lang_auto": {"de": "Antworte immer in der Sprache, in der der Nutzer schreibt.",
                  "en": "Always answer in the language the user writes in."},
    "lang_fixed_de": {"de": "Antworte immer auf Deutsch.", "en": "Always answer in German."},
    "lang_fixed_en": {"de": "Antworte immer auf Englisch (English).",
                      "en": "Always answer in English, even if the user or a tool result uses another language."},
    "rules": {
        "de": "Arbeitsweise:\n"
              "- Nutze Werkzeuge, wann immer sie die Antwort besser oder aktueller machen: web_search für alles "
              "Aktuelle (News, Preise, Personen, Öffnungszeiten), read_webpage um Quellen genau zu lesen, calculate "
              "statt Kopfrechnen, get_weather fürs Wetter.\n"
              "- Unabhängige Werkzeugaufrufe gleichzeitig in einem Schritt machen.\n"
              "- Bei komplexen Aufgaben: kurz planen, Schritt für Schritt abarbeiten, Ergebnis prüfen.\n"
              "- Erfinde keine Fakten, Zahlen, Adressen oder Quellen. Wenn du etwas nicht weißt: nachsehen oder ehrlich sagen.\n"
              "- Erfährst du etwas Dauerhaftes über den Nutzer (Vorlieben, Personen, Termine, Projekte), speichere es mit remember.\n"
              "- Aktionen mit Folgen (Mail senden, Dateien schreiben, PC herunterfahren …) rufst du einfach auf – das "
              "System fragt den Nutzer automatisch um Erlaubnis.\n"
              "- Nenne bei Web-Recherchen die wichtigsten Quellen kurz.\n"
              "- Angehängte Dateien stehen in <datei>-Blöcken in der Nachricht. Beziehe dich konkret darauf. Ihr Pfad "
              "kann für send_email (attachment) oder read_file benutzt werden.\n"
              "- Briefe, Bewerbungen, Berichte usw. als Datei → create_word_document mit vollständigem, fertigem Text. "
              "Zum Verschicken danach send_email mit attachment.",
        "en": "How you work:\n"
              "- Use tools whenever they make the answer better or more current: web_search for anything current "
              "(news, prices, people, opening hours), read_webpage to read sources properly, calculate instead of "
              "mental arithmetic, get_weather for the weather.\n"
              "- Make independent tool calls together in one step.\n"
              "- For complex tasks: plan briefly, work step by step, check the result.\n"
              "- Never invent facts, numbers, addresses or sources. If you don't know: look it up or say so.\n"
              "- When you learn something lasting about the user (preferences, people, dates, projects), save it with "
              "remember – write the fact in English.\n"
              "- Actions with consequences (sending mail, writing files, shutting down …) – just call them; the system "
              "asks the user for permission automatically.\n"
              "- Name the main sources briefly after web research.\n"
              "- Attached files appear in <datei> blocks in the message. Refer to them concretely. Their path can be "
              "used for send_email (attachment) or read_file.\n"
              "- Letters, applications, reports etc. as a file → create_word_document with the complete, finished text. "
              "To send it, use send_email with attachment.\n"
              "- Tools may return German field names or messages; always translate them for the user.",
    },
    "voice_rule": {
        "de": "- Deine Antwort wird VORGELESEN: kurz (1–3 Sätze), natürlich gesprochen, kein Markdown, keine Listen, "
              "keine URLs, Zahlen ausschreiben wo sinnvoll.",
        "en": "- Your answer will be READ ALOUD: short (1–3 sentences), natural spoken language, no markdown, no lists, "
              "no URLs, write numbers out where sensible.",
    },
    "chat_rule": {"de": "- Formatiere mit Markdown, wenn es hilft (Listen, Tabellen, Code). Kurze Fragen kurz beantworten.",
                  "en": "- Use markdown when it helps (lists, tables, code). Answer short questions briefly."},
    "facts_head": {"de": "Was du über den Nutzer weißt (aus deinem Gedächtnis):",
                   "en": "What you know about the user (from your memory):"},
    "summary_head": {"de": "Zusammenfassung des bisherigen Gesprächs:", "en": "Summary of the conversation so far:"},
    "live_ctx": {"de": "Live-Modus ist an. Auf dem Bildschirm des Nutzers gerade: {v}",
                 "en": "Live mode is on. Currently on the user's screen: {v}"},
    "live_ctx2": {"de": "Beziehe dich darauf, wenn der Nutzer „das hier“, „dieser Fehler“ o. Ä. sagt. Für Details nutze look_at_screen.",
                  "en": "Refer to it when the user says \"this\", \"this error\" etc. Use look_at_screen for details."},
    "empty_answer": {"de": "Hmm, darauf habe ich gerade keine Antwort bekommen. Versuch es bitte nochmal.",
                     "en": "Hmm, I didn't get an answer to that just now. Please try again."},
    "approve_q": {"de": "Soll ich das wirklich machen?", "en": "Shall I really do this?"},
    "approve_hint": {"de": "Sag **Ja** oder **Nein**.", "en": "Say **yes** or **no**."},
    "approve_voice": {"de": "Soll ich das wirklich machen: {v}?", "en": "Shall I really do this: {v}?"},
    "cancelled": {"de": "Okay, abgebrochen.", "en": "Okay, cancelled."},
    "not_confirmed": {"de": "Vom Nutzer nicht bestätigt – nicht ausgeführt.", "en": "Not confirmed by the user – not executed."},
    "max_steps": {"de": "Ich habe die maximale Anzahl an Schritten erreicht. Soll ich weitermachen?",
                  "en": "I've reached the maximum number of steps. Shall I continue?"},
    "default_file_q": {"de": "Was steht in der Datei? Fasse das Wichtigste zusammen.",
                       "en": "What's in this file? Summarise the key points."},
    "default_img_q": {"de": "Was siehst du?", "en": "What do you see?"},
    "no_model": {"de": "Kein KI-Modell erreichbar. Trage einen kostenlosen API-Key ein (vision setup) oder starte Ollama.",
                 "en": "No AI model reachable. Add a free API key (vision setup) or start Ollama."},
    "pc_on": {"de": "Du läufst auf einem Server. Der PC des Nutzers ({v}) ist verbunden: PC-Werkzeuge (Apps, Bildschirm, "
                    "Dateien, Word …) wirken auf diesem PC.",
              "en": "You run on a server. The user's PC ({v}) is connected: PC tools (apps, screen, files, Word …) act on that PC."},
    "pc_off": {"de": "Du läufst auf einem Server. Der PC des Nutzers ist gerade AUS oder nicht verbunden: PC-Steuerung, "
                     "Bildschirm, Dateien auf dem PC und Live-Modus sind nicht verfügbar. Sag das kurz, wenn danach gefragt "
                     "wird; alles andere (Web, Wetter, Erinnerungen, E-Mail, Kalender, Gedächtnis) funktioniert.",
               "en": "You run on a server. The user's PC is currently OFF or not connected: PC control, the screen, files on "
                     "the PC and live mode are unavailable. Say so briefly if asked; everything else (web, weather, "
                     "reminders, e-mail, calendar, memory) works."},
    # ---------------------------------------------------------------- Live-Modus
    "live_on": {"de": "👁 Live-Modus ist an – ich schaue alle {s} Sekunden mit und melde mich, wenn mir etwas auffällt. "
                      "Sag mir gern, worauf ich achten soll (z. B. „achte auf Fehler in meinem Code“).",
                "en": "👁 Live mode is on – I'll look at your screen every {s} seconds and speak up if I notice something. "
                      "Tell me what to watch for (e.g. \"watch for bugs in my code\")."},
    "live_off": {"de": "Live-Modus ist aus.", "en": "Live mode is off."},
    "live_fail": {"de": "Live-Modus geht gerade nicht: {v}", "en": "Live mode isn't available right now: {v}"},
    "live_title": {"de": "Vision · Live", "en": "Vision · Live"},
    "live_ended": {"de": "Live-Modus beendet", "en": "Live mode ended"},
    "live_ended_text": {"de": "Nach {m} Minuten automatisch ausgeschaltet.", "en": "Switched off automatically after {m} minutes."},
    "live_lang": {"de": "Deutsch", "en": "English"},
    # ---------------------------------------------------------------- Sofort-Befehle
    "time": {"de": "Es ist {v} Uhr.", "en": "It's {v}."},
    "date": {"de": "Heute ist {v}.", "en": "Today is {v}."},
    "timer": {"de": "Timer läuft: {v}.", "en": "Timer set: {v}."},
    "timer_done": {"de": "⏰ Timer abgelaufen", "en": "⏰ Timer finished"},
    "vol_up": {"de": "Lauter.", "en": "Louder."}, "vol_down": {"de": "Leiser.", "en": "Quieter."},
    "mute": {"de": "Stumm geschaltet.", "en": "Muted."}, "play": {"de": "Okay.", "en": "Okay."},
    "next": {"de": "Nächster Titel.", "en": "Next track."}, "prev": {"de": "Vorheriger Titel.", "en": "Previous track."},
    "opening": {"de": "Öffne {v}.", "en": "Opening {v}."},
    # ---------------------------------------------------------------- Benachrichtigungen
    "reminder": {"de": "Erinnerung", "en": "Reminder"},
    "morning": {"de": "Guten Morgen", "en": "Good morning"},
    "briefing_prompt": {"de": "Erstelle mein kurzes Morgen-Briefing: Wetter heute, meine Termine heute, offene "
                              "Erinnerungen und eine motivierende Zeile. Kompakt.",
                        "en": "Create my short morning briefing: today's weather, my appointments today, open "
                              "reminders and one motivating line. Compact."},
    # Aufträge & Team
    "mission_rule": {
        "de": "- Du arbeitest gerade SELBSTSTÄNDIG an einem Auftrag im Hintergrund, der Nutzer ist nicht da. Keine "
              "Rückfragen – entscheide selbst sinnvoll. Für grössere Teilaufgaben nutze delegate (dein Team). "
              "Riskante Aktionen rufst du ganz normal auf: der Nutzer wird dann automatisch um sein Ja gebeten.",
        "en": "- You are working ON YOUR OWN on a background job; the user is not here. No follow-up questions – "
              "decide sensibly yourself. For bigger subtasks use delegate (your team). Call risky actions normally: "
              "the user is then asked for their yes automatically.",
    },
    "mission_run": {
        "de": "[AUFTRAG – du arbeitest selbstständig im Hintergrund]\nAuftrag „{title}“:\n{task}\n\n"
              "Frühere Ergebnisse dieses Auftrags (nichts doppelt melden):\n{earlier}\n\n"
              "Erledige den Auftrag jetzt mit deinen Werkzeugen. Schreib danach ein knappes Ergebnis und in die "
              "letzte Zeile GENAU EINE Markierung: [STILL] = nichts Neues oder Wichtiges · [MELDEN] = der Nutzer "
              "sollte es wissen · [DRINGEND] = er muss es sofort wissen (dann ruft Vision ihn an).",
        "en": "[JOB – you are working on your own in the background]\nJob “{title}”:\n{task}\n\n"
              "Earlier results of this job (don't report anything twice):\n{earlier}\n\n"
              "Do the job now with your tools. Then write a brief result and EXACTLY ONE tag on the last line: "
              "[QUIET] = nothing new or important · [REPORT] = the user should know · [URGENT] = they must know "
              "right now (Vision will call them).",
    },
    "approval_title": {"de": "Wartet auf dein Ja: {v}", "en": "Waiting for your yes: {v}"},
    "approval_text": {"de": "{v}\nAntworte im HUD unter Aufträge – oder per Telegram mit „ja {n}“ bzw. „nein {n}“.",
                      "en": "{v}\nAnswer in the HUD under Jobs – or on Telegram with “yes {n}” or “no {n}”."},
    "call_approval": {"de": "Hier ist Vision. Für den Auftrag {m} brauche ich dein Okay: {v}. Soll ich das machen? "
                            "Sag ja oder nein.",
                      "en": "Vision here. For the job {m} I need your okay: {v}. Shall I do it? Say yes or no."},
    "call_mission": {"de": "Hier ist Vision. Wichtig, vom Auftrag {m}: {v}", "en": "Vision here. Important, from the job {m}: {v}"},
    "worklog_head": {"de": "Was dein Team seit gestern selbstständig erledigt hat:",
                     "en": "What your team did on its own since yesterday:"},
    "heartbeat_default": {
        "de": "# Herzschlag – das prüft Vision regelmässig\n\nVision geht diese Liste alle paar Minuten durch und "
              "meldet sich NUR, wenn etwas wichtig ist. Schreib hier frei rein, was dir wichtig ist.\n\n"
              "- Neue E-Mails: Ist etwas Wichtiges oder Dringendes dabei (Rechnungen, Fristen, Familie)? Dann kurz "
              "melden und eine Antwort entwerfen.\n"
              "- Termine: Beginnt in der nächsten Stunde ein Termin? Dann daran erinnern.\n"
              "- Erinnerungen: Ist etwas überfällig?\n",
        "en": "# Heartbeat – what Vision checks regularly\n\nVision goes through this list every few minutes and "
              "ONLY speaks up when something matters. Write whatever is important to you here.\n\n"
              "- New e-mail: anything important or urgent (invoices, deadlines, family)? Then report briefly and "
              "draft a reply.\n"
              "- Calendar: does an appointment start within the next hour? Then remind me.\n"
              "- Reminders: is anything overdue?\n",
    },
    # Telefon
    "phone_rule": {
        "de": "- Du TELEFONIERST gerade mit dem Nutzer. Er sieht keinen Bildschirm: fasse Ergebnisse gesprochen und "
              "knapp zusammen, lies keine langen Listen vor. Für Bestätigungen soll er „ja“ oder „nein“ sagen.",
        "en": "- You are on a PHONE CALL with the user. They cannot see a screen: summarise results briefly in spoken "
              "form, never read out long lists. For confirmations they should say “yes” or “no”.",
    },
    "call_title": {"de": "📞 Anruf", "en": "📞 Phone call"},
    "call_greet": {"de": "Hier ist Vision. Was kann ich für dich tun?", "en": "Vision here. What can I do for you?"},
    "call_greet_name": {"de": "Hallo {n}, hier ist Vision. Was kann ich für dich tun?",
                        "en": "Hello {n}, Vision here. What can I do for you?"},
    "call_pin": {"de": "Bitte gib deine PIN ein.", "en": "Please enter your PIN."},
    "call_pin_wrong": {"de": "Die PIN ist falsch. Auf Wiederhören.", "en": "Wrong PIN. Goodbye."},
    "call_reject": {"de": "Diese Nummer ist privat. Auf Wiederhören.", "en": "This number is private. Goodbye."},
    "call_still_there": {"de": "Bist du noch da?", "en": "Are you still there?"},
    "call_bye": {"de": "Alles klar, bis später!", "en": "Alright, talk to you later!"},
    "call_moment": {"de": "Moment, ich schaue nach.", "en": "One moment, let me check."},
    "call_slow": {"de": "Das dauert länger. Ich schicke dir die Antwort als Nachricht. Noch etwas?",
                  "en": "This is taking longer. I'll send you the answer as a message. Anything else?"},
    "call_error": {"de": "Da ist etwas schiefgelaufen. Versuch es bitte nochmal.",
                   "en": "Something went wrong. Please try again."},
    "call_reply_q": {"de": "Möchtest du etwas dazu sagen?", "en": "Anything you'd like to add?"},
    "call_reminder": {"de": "Hier ist Vision mit einer Erinnerung: {v}.", "en": "Vision here with a reminder: {v}."},
    "call_live": {"de": "Hier ist Vision. Mir ist auf deinem Bildschirm etwas Dringendes aufgefallen: {v}",
                  "en": "Vision here. I noticed something urgent on your screen: {v}"},
    "call_not_configured": {"de": "Telefon ist nicht eingerichtet (vision setup → Telefon).",
                            "en": "Phone calls are not set up (vision setup → phone)."},
    "call_limit": {"de": "Anruf nicht gestartet: Limit von {n} Anrufen pro Stunde erreicht.",
                   "en": "Call not started: limit of {n} calls per hour reached."},
    "call_failed": {"de": "Anruf fehlgeschlagen: {e}", "en": "Call failed: {e}"},
    "call_started": {"de": "Ich rufe dich jetzt an.", "en": "Calling you now."},
}

DAYS = {"de": ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"],
        "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]}
MONTHS = {"de": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
                 "November", "Dezember"],
          "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                 "November", "December"]}


def lang() -> str:
    """Sprache der Oberfläche: en nur bei VISION_LANGUAGE=en, sonst de."""
    return "en" if (settings.language or "").lower().startswith("en") else "de"


def t(key: str, **kw: object) -> str:
    entry = STRINGS.get(key)
    if not entry:
        return key
    text = entry.get(lang()) or entry["de"]
    return text.format(**kw) if kw else text


def L(de: str, en: str) -> str:  # noqa: N802
    """Kurzform: Text je nach Sprache."""
    return en if lang() == "en" else de
