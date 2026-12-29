// Sofortbefehle: funktionieren ohne KI und ohne Internet (Deutsch und Englisch).
// parse(text) → {type, …} oder null. Ausführen tut app.js.

const NUM = {
  ein: 1, eine: 1, einen: 1, eins: 1, one: 1, a: 1, an: 1, zwei: 2, two: 2, drei: 3, three: 3, vier: 4, four: 4,
  fünf: 5, fuenf: 5, five: 5, sechs: 6, six: 6, sieben: 7, seven: 7, acht: 8, eight: 8, neun: 9, nine: 9,
  zehn: 10, ten: 10, elf: 11, eleven: 11, zwölf: 12, zwoelf: 12, twelve: 12, fünfzehn: 15, fifteen: 15,
  zwanzig: 20, twenty: 20, dreissig: 30, dreißig: 30, thirty: 30, vierzig: 40, forty: 40, fünfzig: 50, fifty: 50,
  halbe: 0.5, half: 0.5,
};

export function norm(s) {
  return String(s || "").toLowerCase()
    .replace(/[„“”"!?¿¡]/g, "").replace(/\s+/g, " ").trim()
    .replace(/[.,;:]+$/g, "");
}

const num = w => (w == null ? NaN : /^\d+([.,]\d+)?$/.test(w) ? parseFloat(w.replace(",", ".")) : (NUM[w] ?? NaN));

/** Stück aus dem normalisierten Text in Original-Schreibweise zurückholen. */
export function orig(raw, piece) {
  const i = String(raw).toLowerCase().indexOf(piece);
  return i >= 0 ? String(raw).slice(i, i + piece.length) : piece;
}

// ---------------------------------------------------------------- Uhrzeiten
/** "7", "7:30", "7.30", "19 uhr 30", "halb 8", "viertel nach 7", "5.30 pm", "noon" → {h, m} */
export function parseClock(text) {
  const t = norm(text);
  let m;
  if ((m = t.match(/\bhalb (\d{1,2})\b/))) return fix(+m[1] - 1, 30, t);
  if ((m = t.match(/\bviertel nach (\d{1,2})\b/))) return fix(+m[1], 15, t);
  if ((m = t.match(/\bviertel vor (\d{1,2})\b/))) return fix(+m[1] - 1, 45, t);
  if ((m = t.match(/\b(?:quarter past) (\d{1,2})\b/))) return fix(+m[1], 15, t);
  if ((m = t.match(/\b(?:quarter to) (\d{1,2})\b/))) return fix(+m[1] - 1, 45, t);
  if ((m = t.match(/\bhalf past (\d{1,2})\b/))) return fix(+m[1], 30, t);
  if (/\b(mittag|noon|midday)\b/.test(t) && !/\d/.test(t)) return { h: 12, m: 0 };
  if (/\b(mitternacht|midnight)\b/.test(t)) return { h: 0, m: 0 };
  if ((m = t.match(/\b(\d{1,2})[:.h](\d{2})\s*(am|pm|a\.m|p\.m)?\b/))) return fix(+m[1], +m[2], t, m[3]);
  if ((m = t.match(/\b(\d{1,2})\s*uhr\s*(\d{1,2})?\b/))) return fix(+m[1], m[2] ? +m[2] : 0, t);
  if ((m = t.match(/\b(\d{1,2})\s*(am|pm|a\.m|p\.m)\b/))) return fix(+m[1], 0, t, m[2]);
  if ((m = t.match(/\b(?:um|at|auf|for|für)\s+(\d{1,2})\b(?![:.\d]| ?(min|minute|stunde|hour|sek|sec))/))) return fix(+m[1], 0, t);
  return null;
}

function fix(h, min, t, ampm) {
  if (ampm) {
    const pm = ampm.startsWith("p");
    if (pm && h < 12) h += 12;
    if (!pm && h === 12) h = 0;
  } else if (h < 12 && /\b(abends|abend|nachmittags|heute abend|tonight|in the evening|in the afternoon|pm)\b/.test(t)) {
    h += 12;
  }
  if (h < 0 || h > 23 || min < 0 || min > 59) return null;
  return { h, m: min };
}

/** Dauer in Sekunden: "10 minuten", "1 stunde 20 minuten", "eine halbe stunde", "90 seconds" */
export function parseDuration(text) {
  const t = norm(text);
  let total = 0, found = false, m;
  const re = /(\d+(?:[.,]\d+)?|[a-zäöüß]+)\s*(stunden|stunde|std|h|hours|hour|hrs|hr|minuten|minute|min|mins|minutes|sekunden|sekunde|sek|s|seconds|second|secs|sec)\b/g;
  while ((m = re.exec(t))) {
    let n = num(m[1]);
    if (Number.isNaN(n)) continue;
    const u = m[2];
    const mult = /^(stunde|std|h|hour|hrs|hr)/.test(u) ? 3600 : /^(min)/.test(u) ? 60 : 1;
    total += n * mult; found = true;
  }
  if (/\bhalbe stunde|half an hour\b/.test(t)) { total = Math.max(total, 1800); found = true; }
  if (/\b(eine|einer|an|one) stunde|an hour\b/.test(t) && !found) { total = 3600; found = true; }
  return found ? Math.round(total) : null;
}

/** Zeitpunkt für Erinnerungen: "in 20 minuten", "um 17 uhr", "morgen um 8", "tomorrow at 5 pm" */
export function parseWhen(text, now = new Date()) {
  const t = norm(text);
  if (/\b(in|nach|after)\b/.test(t)) {
    const d = parseDuration(t.replace(/^.*?\b(in|nach|after)\b/, ""));
    if (d) return new Date(now.getTime() + d * 1000);
  }
  const c = parseClock(t);
  if (!c) return null;
  const when = new Date(now);
  when.setSeconds(0, 0);
  when.setHours(c.h, c.m);
  const tomorrow = /\b(morgen|tomorrow)\b/.test(t) && !/\b(heute morgen|this morning)\b/.test(t);
  if (/\b(übermorgen|day after tomorrow)\b/.test(t)) when.setDate(when.getDate() + 2);
  else if (tomorrow) when.setDate(when.getDate() + 1);
  else if (when <= now) when.setDate(when.getDate() + 1);
  return when;
}

// ---------------------------------------------------------------- Einstellungen
const SETTINGS = [
  [/\b(wlan|wifi|wi-fi|w-lan)\b/, "wifi"], [/\bbluetooth\b/, "bluetooth"], [/\b(display|bildschirm|anzeige|screen)\b/, "display"],
  [/\b(ton|töne|sound|klingelton)\b/, "sound"], [/\b(akku|batterie|battery)\b/, "battery"], [/\b(standort|location|gps)\b/, "location"],
  [/\b(bedienungshilfe|bedienungshilfen|accessibility)\b/, "accessibility"], [/\b(hotspot|tethering)\b/, "hotspot"],
  [/\b(flugmodus|airplane|flight mode)\b/, "airplane"], [/\b(nfc)\b/, "nfc"], [/\b(speicher|storage)\b/, "storage"],
  [/\b(nicht stören|do not disturb|dnd)\b/, "dnd"], [/\b(apps?)\b/, "apps"], [/\b(datum|uhrzeit|date)\b/, "date"],
  [/\b(mobile daten|mobilfunk|mobile data|data roaming)\b/, "data"],
];

// ---------------------------------------------------------------- Befehle
export function parse(input) {
  const raw = String(input || "").trim();
  let t = norm(raw);
  if (!t) return null;
  let m;

  // „… auf dem PC“ geht an den gekoppelten PC/Server
  if ((m = t.match(/^(.*?)\s*(?:auf dem|am|on my|on the) (pc|computer|laptop|server)$/)) || (m = t.match(/^(?:auf dem|am|on my|on the) (pc|computer|laptop|server)[,:]?\s+(.*)$/))) {
    const rest = m[1] && !["pc", "computer", "laptop", "server"].includes(m[1]) ? m[1] : m[2];
    return { type: "pc", text: rest };
  }
  // „… auf dem Handy“ ist eindeutig hier
  t = t.replace(/\s*(auf dem handy|am handy|on my phone|on the phone)$/, "");

  if (/^(stopp?|stop|halt|sei still|ruhe|be quiet|shut up|abbrechen|cancel)$/.test(t)) return { type: "stop" };
  if (/^(neuer chat|neues gespräch|new chat|new conversation)$/.test(t)) return { type: "newchat" };

  // Uhrzeit / Datum
  if (/^(wie spät ist es|wie viel uhr ist es|wieviel uhr ist es|uhrzeit|what time is it|what's the time|whats the time|time)$/.test(t)) return { type: "time" };
  if (/^(welcher tag ist heute|welches datum (ist heute|haben wir)|datum|what day is it|what's the date|whats the date|what is the date|today's date)$/.test(t)) return { type: "date" };

  // Akku
  if (/^(akku|akkustand|wie (voll|viel) (ist mein |ist der )?akku|wie viel akku( habe ich)?|batterie(stand)?|battery|what's my battery|whats my battery|battery level|how much battery( do i have)?)$/.test(t)) return { type: "battery" };

  // Taschenlampe
  if ((m = t.match(/^(?:(?:mach|schalte?|turn|switch)\s+)?(?:die\s+|the\s+)?(taschenlampe|lampe|flashlight|torch|blitz)\s*(an|ein|on|aus|off)?$|^(?:(?:mach|schalte?|turn|switch)\s+)(an|ein|on|aus|off)\s+(?:die\s+|the\s+)?(taschenlampe|flashlight|torch)$/))) {
    const word = m[2] || m[3] || "an";
    return { type: "torch", on: !/^(aus|off)$/.test(word) };
  }

  // Lautstärke
  if ((m = t.match(/^(?:(?:stell|setz|mach)\w*\s+(?:die\s+)?)?(?:lautstärke|volume|ton)\s*(?:auf|to|at)?\s*(\d{1,3})\s*(%|prozent|percent)?$/)) ||
      (m = t.match(/^(?:set\s+)?(?:the\s+)?volume\s+(?:to\s+)?(\d{1,3})\s*(%|percent)?$/))) return { type: "volume", percent: Math.min(100, +m[1]) };
  if (/^(lauter|mach lauter|louder|volume up|turn it up)$/.test(t)) return { type: "volume", step: "up" };
  if (/^(leiser|mach leiser|quieter|volume down|turn it down)$/.test(t)) return { type: "volume", step: "down" };
  if (/^(stumm|ton aus|lautlos|mute|unmute|ton an)$/.test(t)) return { type: "volume", step: /unmute|ton an/.test(t) ? "unmute" : "mute" };

  // Musik
  if (/^(pause|pausieren|musik pausieren|pause (the )?music|halt die musik an)$/.test(t)) return { type: "media", action: "pause" };
  if (/^(weiter ?spielen|spiel weiter|play|resume|fortsetzen|musik an|continue (the )?music)$/.test(t)) return { type: "media", action: "play" };
  if (/^(nächstes? (lied|song|titel)|next( song| track)?|skip|überspringen)$/.test(t)) return { type: "media", action: "next" };
  if (/^(vorheriges? (lied|song|titel)|letzte[sn]? (lied|song)|previous( song| track)?|zurück zum letzten lied)$/.test(t)) return { type: "media", action: "previous" };

  // Wecker
  if (/\b(wecker|weck mich|wecke mich|alarm|wake me)\b/.test(t) && !/\b(lösch|delete|cancel|aus)\b/.test(t)) {
    const c = parseClock(t);
    if (c) {
      let label = "";
      if ((m = t.match(/\b(?:für|for|mit dem titel|called|labelled)\s+(?!\d)([a-zäöüß ]{3,30})$/))) label = m[1];
      return { type: "alarm", hour: c.h, minute: c.m, label };
    }
  }

  // Timer
  if (/\b(timer|countdown|stoppuhr)\b/.test(t)) {
    const s = parseDuration(t);
    if (s) return { type: "timer", seconds: s };
  }

  // Erinnerung
  if ((m = t.match(/^(?:bitte\s+)?(?:erinnere?|erinner) mich\s+(.*)$/)) || (m = t.match(/^remind me\s+(.*)$/))) {
    const rest = m[1];
    const at = parseWhen(rest);
    if (at) {
      let what = rest
        .replace(/\b(in|nach|after)\s+(\d+|[a-zäöüß]+)\s*(stunden|stunde|std|minuten|minute|min|sekunden|hours?|minutes?|seconds?)(\s+und\s+\d+\s*(minuten|minutes))?/g, " ")
        .replace(/\b(übermorgen|morgen früh|morgen|heute abend|heute|tomorrow|today|tonight|this evening)\b/g, " ")
        .replace(/\b(um|at|gegen)\s+(halb\s+)?\d{1,2}([:.]\d{2})?\s*(uhr\s*\d{0,2}|am|pm)?/g, " ")
        .replace(/\b(halb|viertel nach|viertel vor)\s+\d{1,2}\b/g, " ")
        .replace(/^\s*(daran|an|dass|to|that|about)\s+/, "")
        .replace(/\s+(daran|an|zu)$/, "")
        .replace(/\s+/g, " ").trim();
      what = what.replace(/^[,\s]*(daran|an|dass|to|that|about)[,\s]+/, "").replace(/^[,\s]+/, "").replace(/\s+(an|zu)$/, "").trim();
      if (what) return { type: "remind", at: at.getTime(), text: orig(raw, what) };
    }
  }

  // Anrufen (nur Nummern – drücken tust du selbst)
  if ((m = t.match(/^(?:ruf[e]?|call|wähle|dial)\s+(\+?[\d ]{5,20})\s*(?:an)?$/)) || (m = t.match(/^anrufen\s+(\+?[\d ]{5,20})$/))) return { type: "dial", number: m[1].replace(/\s/g, "") };

  // Benachrichtigungen
  if (/^(lies|lese|zeig|read|show)( mir)? (meine |die |my )?(benachrichtigungen|mitteilungen|notifications)( vor)?$/.test(t)) return { type: "notices" };
  if ((m = t.match(/^(?:hab(?:e)? ich |gibt es |any |do i have )?(?:neue |new )?(?:nachrichten|messages|mitteilungen|notifications) (?:von|from) (.+?)\??$/))) return { type: "notices", from: m[1] };
  if ((m = t.match(/^(?:lies|read)(?: mir)? (?:meine |my )?(.+?) (?:nachrichten|messages)(?: vor)?$/))) return { type: "notices", app: m[1] };
  if ((m = t.match(/^(?:antworte|antwort an|schreib(?:e)? zurück an|reply to|answer)\s+(.+?)(?:,|:)?\s+(?:dass|that|mit|with|:)\s+(.+)$/))) {
    const rm = raw.match(/\s(?:dass|that|mit|with)\s+(.+)$/i) || raw.match(/:\s*(.+)$/);
    return { type: "reply", to: m[1], text: (rm ? rm[1] : m[2]).trim() };
  }

  // Einstellungen öffnen (vor „öffne …“)
  if ((m = t.match(/^(?:öffne|oeffne|zeig|open|show)\s+(?:die\s+|the\s+|my\s+)?(.+?)\s*[- ]?(einstellungen|settings)$/))) {
    const hit = SETTINGS.find(([re]) => re.test(m[1]));
    return { type: "settings", page: hit ? hit[1] : "" };
  }
  if (/^(einstellungen|settings)( öffnen)?$/.test(t)) return { type: "settings", page: "" };

  // App öffnen
  if ((m = t.match(/^(?:öffne|oeffne|starte|start|open|launch|geh zu|go to)\s+(?:die\s+|the\s+|my\s+)?(.+?)(?:\s+app)?$/))) {
    const app = m[1].trim();
    if (app && app.length <= 40 && !/\b(und|and|dann|then)\b/.test(app)) return { type: "open", app };
  }

  // Wetter ohne KI-Schlüssel (Open-Meteo)
  if ((m = t.match(/^(?:wie (?:wird|ist) das )?wetter(?: (heute|morgen|übermorgen))?(?: in ([a-zäöüß .-]+?))?(?: (heute|morgen))?$/)) ||
      (m = t.match(/^(?:what's the |whats the |how's the )?weather(?: (today|tomorrow))?(?: in ([a-z .-]+?))?(?: (today|tomorrow))?$/))) {
    const day = /morgen|tomorrow/.test(m[1] || m[3] || "") ? 1 : /übermorgen/.test(m[1] || "") ? 2 : 0;
    return { type: "weather", city: (m[2] || "").trim(), day };
  }
  if ((m = t.match(/^(?:wird es|regnet es|will it rain|is it going to rain)( morgen| tomorrow| heute| today)?(?: in ([a-zäöüß .-]+))?\??$/))) {
    return { type: "weather", city: (m[2] || "").trim(), day: /morgen|tomorrow/.test(m[1] || "") ? 1 : 0, rain: true };
  }

  // Morgenbriefing
  if ((m = t.match(/^(?:mein |my )?(?:morgenbriefing|morgen-briefing|briefing|morning brief(?:ing)?|guten morgen briefing)(?: (?:für|for) (.+))?$/))) return { type: "brief", city: (m[1] || "").trim() };

  // Beibringen
  if ((m = t.match(/^(?:lass mich dir zeigen,? wie (?:man )?|ich zeige dir,? wie (?:man )?|bring dir bei,? (?:wie man )?|lern(?:e)?,? (?:wie man )?|let me teach you (?:how )?(?:to )?|learn (?:how )?to )(.+)$/))) return { type: "teach", name: m[1].replace(/\s+(geht|macht)$/, "").trim() };
  if (/^(was hast du gelernt|was kannst du (alles )?(schon|von mir)|what have i taught you|what did i teach you)$/.test(t)) return { type: "lessons" };

  // Pilot ausdrücklich
  if ((m = t.match(/^pilot[,:]?\s+(.+)$/))) return { type: "pilot", goal: m[1] };

  return null;
}
