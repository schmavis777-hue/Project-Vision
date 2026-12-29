// Werkzeuge für die KI auf dem Handy (wenn kein PC gekoppelt ist oder er schläft).
import { native } from "./native.js";
import { store } from "./store.js";
import * as web from "./web.js";
import { parseWhen } from "./commands.js";
import { L, lang, fmtTime, fmtDate } from "./i18n.js";

const fn = (name, description, properties = {}, required = []) =>
  ({ type: "function", function: { name, description, parameters: { type: "object", properties, required } } });
const str = d => ({ type: "string", description: d });
const int = d => ({ type: "integer", description: d });

export function schemas({ pilot = true } = {}) {
  const list = [
    fn("web_search", "Im Internet suchen (aktuelle Infos, Fakten, Preise, Sport, Personen). Liefert Titel, Link, Ausschnitt.", { query: str("Suchbegriff") }, ["query"]),
    fn("read_webpage", "Den Text einer Webseite lesen (https-Link aus der Suche).", { url: str("https-Link") }, ["url"]),
    fn("get_weather", "Wetter jetzt und die nächsten Tage für einen Ort.", { city: str("Ort, leer = Wohnort des Nutzers"), days: int("1-7") }),
    fn("get_news", "Aktuelle Schlagzeilen, optional zu einem Thema.", { topic: str("Thema, leer = Top-News") }),
    fn("remember", "Etwas Dauerhaftes über den Nutzer merken (Name, Vorlieben, wo er parkt …).", { text: str("Kurzer Satz") }, ["text"]),
    fn("recall", "Im Gedächtnis suchen, was der Nutzer früher gesagt hat.", { query: str("Suchwörter") }, ["query"]),
    fn("forget", "Etwas aus dem Gedächtnis löschen.", { query: str("Was vergessen werden soll") }, ["query"]),
    fn("set_reminder", "Erinnerung als Benachrichtigung auf dem Handy, z. B. when='morgen um 8' oder 'in 20 minuten'.", { text: str("Woran erinnern"), when: str("Zeitpunkt in Worten oder ISO") }, ["text", "when"]),
    fn("set_alarm", "Wecker in der Uhr-App stellen.", { hour: int("0-23"), minute: int("0-59"), label: str("Name, optional") }, ["hour"]),
    fn("set_timer", "Timer in der Uhr-App starten.", { seconds: int("Dauer in Sekunden"), label: str("optional") }, ["seconds"]),
    fn("open_app", "Eine App auf dem Handy öffnen.", { name: str("App-Name, z. B. WhatsApp") }, ["name"]),
    fn("open_link", "Einen Link im Browser oder einer App öffnen (https, maps, …).", { url: str("Link") }, ["url"]),
    fn("phone_control", "Handy steuern: Taschenlampe, Lautstärke, Musik, Akku.", {
      action: { type: "string", enum: ["torch_on", "torch_off", "volume", "volume_up", "volume_down", "mute", "play", "pause", "next", "previous", "battery"] },
      percent: int("Lautstärke 0-100 (nur bei volume)"),
    }, ["action"]),
    fn("read_notifications", "Benachrichtigungen/Nachrichten auf dem Handy lesen (WhatsApp, SMS, Mail …).", { app: str("nur diese App, optional"), from: str("nur von dieser Person, optional") }),
    fn("reply_to_message", "Auf eine Nachricht aus den Benachrichtigungen antworten. Fragt den Nutzer vorher.", { to: str("Name der Person"), text: str("Antworttext") }, ["to", "text"]),
    fn("compose_sms", "SMS vorbereiten (der Nutzer drückt selbst auf Senden).", { number: str("Telefonnummer"), text: str("Text") }, ["number", "text"]),
    fn("dial", "Wähltastatur mit einer Nummer öffnen (der Nutzer drückt selbst auf Anrufen).", { number: str("Telefonnummer") }, ["number"]),
    fn("calculate", "Rechnen (z. B. '15% von 80' als '80*0.15').", { expression: str("Rechenausdruck") }, ["expression"]),
  ];
  if (pilot) list.push(fn("use_phone",
    "Pilot: in ANDEREN Apps auf dem Handy etwas tun (tippen, schreiben, scrollen), z. B. 'In Spotify die Playlist Chill abspielen' " +
    "oder 'In der Uhr-App einen Wecker um 7 auf Werktage stellen'. Nur nutzen, wenn kein anderes Werkzeug es kann.",
    { goal: str("Genaues Ziel in einem Satz") }, ["goal"]));
  return list;
}

/** Rechnen ohne eval: + - * / % ^ ( ) und Zahlen. */
export function calculate(expr) {
  const src = String(expr).replace(/,/g, ".").replace(/\s+/g, "").replace(/×/g, "*").replace(/÷/g, "/");
  if (!/^[\d.+\-*/%^()]+$/.test(src)) throw new Error("Nur Zahlen und + - * / % ^ ( )");
  let i = 0;
  const peek = () => src[i];
  const num = () => { const m = src.slice(i).match(/^\d+(\.\d+)?/); if (!m) throw new Error("Zahl erwartet"); i += m[0].length; return parseFloat(m[0]); };
  const atom = () => {
    if (peek() === "(") { i++; const v = sum(); if (src[i++] !== ")") throw new Error(") fehlt"); return v; }
    if (peek() === "-") { i++; return -atom(); }
    if (peek() === "+") { i++; return atom(); }
    return num();
  };
  const pow = () => { let v = atom(); while (peek() === "^") { i++; v = Math.pow(v, atom()); } return v; };
  const prod = () => {
    let v = pow();
    while ("*/%".includes(peek() ?? "x")) { const o = src[i++]; const r = pow(); v = o === "*" ? v * r : o === "/" ? v / r : v % r; }
    return v;
  };
  const sum = () => { let v = prod(); while ("+-".includes(peek() ?? "x")) { const o = src[i++]; const r = prod(); v = o === "+" ? v + r : v - r; } return v; };
  const v = sum();
  if (i !== src.length) throw new Error("Unerwartetes Zeichen");
  return Math.round(v * 1e10) / 1e10;
}

const findReply = async (to) => {
  const r = await native.call("notices", { from: to });
  return (r.items || []).find(n => n.canReply);
};

/** Werkzeug ausführen → Text für die KI. ctx: {confirm(text), pilot(goal), say(text)} */
export async function run(name, args = {}, ctx = {}) {
  const s = store.settings();
  switch (name) {
    case "web_search": {
      const res = await web.search(args.query);
      return res.length ? res.map((r, i) => `[${i + 1}] ${r.title}\n${r.url}\n${r.snippet}`).join("\n\n") : "Keine Treffer.";
    }
    case "read_webpage": { const p = await web.readPage(args.url); return `${p.title}\n\n${p.text}`; }
    case "get_weather": {
      const city = args.city || s.city;
      if (!city) return "Kein Ort bekannt – frag den Nutzer nach seinem Ort.";
      const w = await web.weather(city, args.days || 3);
      if (!w) return `Ort „${city}“ nicht gefunden.`;
      return `${w.city} (${w.country}): jetzt ${w.now.temp}°C (gefühlt ${w.now.feels}), ${w.now.desc}, Wind ${w.now.wind} km/h.\n` +
        w.days.map(d => `${d.date}: ${d.desc}, ${d.min}–${d.max}°C, Regen ${d.rain}%`).join("\n");
    }
    case "get_news": {
      const items = await web.news(args.topic || "");
      return items.map(n => `- ${n.title}`).join("\n") || "Keine Schlagzeilen.";
    }
    case "remember": store.remember(args.text); return "Gemerkt.";
    case "recall": { const m = store.recall(args.query); return m.length ? m.map(x => "- " + x.text).join("\n") : "Nichts gefunden."; }
    case "forget": return `${store.forget(args.query)} Einträge gelöscht.`;
    case "set_reminder": {
      let at = Date.parse(args.when);
      if (Number.isNaN(at) || !/\d{4}-\d{2}-\d{2}/.test(args.when)) at = parseWhen(args.when)?.getTime();
      if (!at || at < Date.now() - 60000) return "Fehler: Zeitpunkt nicht verstanden.";
      await native.call("remind", { at, text: args.text });
      return `Erinnerung gestellt: ${fmtDate(at)} ${fmtTime(at)}.`;
    }
    case "set_alarm": await native.call("alarm", { hour: args.hour, minute: args.minute || 0, label: args.label || "" }); return "Wecker gestellt.";
    case "set_timer": await native.call("timer", { seconds: args.seconds, label: args.label || "" }); return "Timer läuft.";
    case "open_app": { const r = await native.call("openApp", { name: args.name }); return r.ok ? `${r.label} geöffnet.` : "App nicht gefunden."; }
    case "open_link": await native.call("view", { url: args.url }); return "Geöffnet.";
    case "phone_control": {
      const a = args.action;
      if (a === "battery") { const b = await native.call("battery"); return `Akku ${b.percent}%${b.charging ? ", lädt" : ""}.`; }
      if (a === "torch_on" || a === "torch_off") return (await native.call("torch", { on: a === "torch_on" })) ? "Erledigt." : "Keine Taschenlampe.";
      if (a === "volume") { const r = await native.call("volume", { percent: args.percent ?? 50 }); return `Lautstärke ${r.percent}%.`; }
      if (a === "volume_up" || a === "volume_down" || a === "mute") { await native.call("volume", { step: a === "mute" ? "mute" : a.slice(7) }); return "Erledigt."; }
      await native.call("media", { action: a }); return "Erledigt.";
    }
    case "read_notifications": {
      const r = await native.call("notices", { app: args.app || "", from: args.from || "" });
      if (!r.enabled) { await native.call("noticeAccess", { open: true }); return "Der Nutzer muss Vision zuerst den Zugriff auf Benachrichtigungen erlauben (Seite wurde geöffnet)."; }
      return (r.items || []).slice(0, 8).map(n => `${n.app} – ${n.title}: ${n.text}${n.canReply ? " (Antwort möglich)" : ""}`).join("\n") || "Keine Benachrichtigungen.";
    }
    case "reply_to_message": {
      const n = await findReply(args.to);
      if (!n) return `Keine Nachricht von ${args.to}, auf die man antworten kann.`;
      const ok = await ctx.confirm?.(L(`Antwort an ${n.title} (${n.app}):\n„${args.text}“`, `Reply to ${n.title} (${n.app}):\n“${args.text}”`), { send: true });
      if (!ok) return "Der Nutzer wollte nicht senden.";
      return (await native.call("noticeReply", { key: n.key, text: args.text })) ? "Gesendet." : "Senden hat nicht geklappt.";
    }
    case "compose_sms": await native.call("sms", { number: args.number, text: args.text }); return "SMS vorbereitet – der Nutzer drückt auf Senden.";
    case "dial": await native.call("dial", { number: args.number }); return "Wähltastatur geöffnet.";
    case "calculate": return String(calculate(args.expression));
    case "use_phone": return ctx.pilot ? await ctx.pilot(args.goal) : "Pilot ist nicht verfügbar.";
    default: return `Unbekanntes Werkzeug ${name}.`;
  }
}

export const LABELS = {
  web_search: ["Suche im Web", "Searching the web"], read_webpage: ["Lese Webseite", "Reading page"], get_weather: ["Hole Wetter", "Getting weather"],
  get_news: ["Lese News", "Reading news"], remember: ["Merke mir das", "Remembering"], recall: ["Erinnere mich", "Recalling"],
  set_reminder: ["Stelle Erinnerung", "Setting reminder"], set_alarm: ["Stelle Wecker", "Setting alarm"], set_timer: ["Starte Timer", "Starting timer"],
  open_app: ["Öffne App", "Opening app"], read_notifications: ["Lese Benachrichtigungen", "Reading notifications"],
  reply_to_message: ["Antworte", "Replying"], use_phone: ["Pilot", "Pilot"], calculate: ["Rechne", "Calculating"],
};
export const label = n => (LABELS[n] || [n, n])[lang() === "de" ? 0 : 1];
