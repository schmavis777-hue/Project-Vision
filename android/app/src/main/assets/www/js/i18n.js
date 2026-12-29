// Deutsch / Englisch. lang() folgt der Einstellung oder der Handysprache.
import { store } from "./store.js";

let forced = null;
export function setLang(l) { forced = l; }
export function lang() {
  const s = forced || store.settings().lang;
  if (s === "de" || s === "en") return s;
  const nav = (globalThis.navigator?.language || "de").toLowerCase();
  return nav.startsWith("de") ? "de" : "en";
}
export const speechLang = () => (lang() === "de" ? "de-CH" : "en-US");

const S = {
  // Oberfläche
  ready: ["Bereit", "Ready"],
  listening: ["Ich höre zu …", "Listening …"],
  thinking: ["Denke nach …", "Thinking …"],
  speaking: ["Spreche …", "Speaking …"],
  tool: ["Arbeite …", "Working …"],
  offline: ["Keine KI bereit", "No AI ready"],
  placeholder: ["Frag Vision etwas …", "Ask Vision anything …"],
  hello: ["Hallo{n}. Tipp auf den Kern und sprich – oder schreib unten.", "Hello{n}. Tap the core and speak – or type below."],
  greet_m: ["Guten Morgen", "Good morning"], greet_d: ["Guten Tag", "Good afternoon"], greet_e: ["Guten Abend", "Good evening"],
  yes: ["Ja", "Yes"], no: ["Nein", "No"], cancel: ["Abbrechen", "Cancel"], save: ["Speichern", "Save"], close: ["Schliessen", "Close"],
  send_it: ["Senden", "Send it"], do_it: ["Ja, machen", "Yes, do it"],
  // Sofortbefehle
  opened: ["{v} ist offen.", "{v} is open."],
  no_app: ["Ich finde keine App namens {v}.", "I can't find an app called {v}."],
  alarm_set: ["Wecker auf {v} gestellt.", "Alarm set for {v}."],
  timer_set: ["Timer für {v} läuft.", "Timer for {v} started."],
  torch_on: ["Taschenlampe an.", "Flashlight on."], torch_off: ["Taschenlampe aus.", "Flashlight off."],
  no_torch: ["Dieses Handy hat keine Taschenlampe.", "This phone has no flashlight."],
  volume: ["Lautstärke {v} Prozent.", "Volume {v} percent."],
  battery: ["Akku bei {v} Prozent{c}.", "Battery at {v} percent{c}."], charging: [", lädt gerade", ", charging"],
  remind_set: ["Okay, ich erinnere dich {w} an: {v}.", "Okay, I'll remind you {w}: {v}."],
  at_time: ["am {d} um {t}", "on {d} at {t}"], today_at: ["um {t}", "at {t}"], tomorrow_at: ["morgen um {t}", "tomorrow at {t}"],
  time_now: ["Es ist {v}.", "It's {v}."], date_now: ["Heute ist {v}.", "Today is {v}."],
  dialing: ["Ich öffne die Wähltastatur mit {v} – drück auf Anrufen.", "Opening the dialer with {v} – press call."],
  settings_open: ["Einstellungen sind offen.", "Settings are open."],
  new_chat: ["Neuer Chat. Worum geht's?", "New chat. What's up?"],
  media_ok: ["Erledigt.", "Done."],
  // Benachrichtigungen
  notices_need: ["Dafür brauche ich einmal deine Erlaubnis. Schalte auf der nächsten Seite Vision ein und frag dann nochmal.",
                 "I need your permission for that once. Switch on Vision on the next page, then ask again."],
  notices_none: ["Keine neuen Benachrichtigungen.", "No new notifications."],
  notices_none_from: ["Nichts von {v}.", "Nothing from {v}."],
  notices_head: ["Du hast {n} Benachrichtigungen.", "You have {n} notifications."],
  notice_item: ["{app}: {title}. {text}", "{app}: {title}. {text}"],
  reply_none: ["Ich finde keine Nachricht von {v}, auf die ich antworten kann.", "I can't find a message from {v} I can reply to."],
  reply_q: ["Soll ich {to} antworten: „{v}“?", "Shall I reply to {to}: “{v}”?"],
  reply_sent: ["Gesendet.", "Sent."], reply_fail: ["Das hat nicht geklappt. Öffne die Nachricht und antworte selbst.", "That didn't work. Open the message and reply yourself."],
  dropped: ["Okay, ich lasse es.", "Okay, I'll leave it."],
  // Wetter
  weather_now: ["In {city} jetzt {temp} Grad, {desc}.", "In {city} it's {temp} degrees now, {desc}."],
  weather_day: ["{day} in {city}: {desc}, {min} bis {max} Grad, Regenrisiko {rain} Prozent.", "{day} in {city}: {desc}, {min} to {max} degrees, {rain} percent chance of rain."],
  weather_city: ["Für welche Stadt? Sag zum Beispiel „Wetter in Zürich“.", "For which city? Say for example “weather in London”."],
  today: ["Heute", "Today"], tomorrow: ["Morgen", "Tomorrow"], aftertomorrow: ["Übermorgen", "The day after tomorrow"],
  // KI
  no_ai: ["Ich habe noch keine KI. Richte unter Einstellungen → KI einen kostenlosen Schlüssel ein, lade Gemma aufs Handy oder kopple deinen PC.",
          "I don't have an AI yet. Add a free key under Settings → AI, download Gemma to the phone or link your PC."],
  all_busy: ["Alle KIs sind gerade besetzt oder nicht erreichbar. Versuch es gleich nochmal.", "All AIs are busy or unreachable right now. Try again in a moment."],
  pc_down: ["Dein PC antwortet nicht – ich mache hier weiter.", "Your PC isn't answering – I'll carry on here."],
  confirm_tool: ["Darf ich das machen?\n{v}", "May I do this?\n{v}"],
  // Pilot
  pilot_need: ["Pilot ist noch nicht eingeschaltet. Unter Einstellungen → Pilot zeige ich dir wie.", "Pilot isn't switched on yet. Settings → Pilot shows you how."],
  pilot_blocked: ["In Bank-, Bezahl- und Passwort-Apps arbeite ich nicht.", "I don't work in banking, payment and password apps."],
  pilot_done: ["Fertig.", "Done."], pilot_stopped: ["Pilot gestoppt.", "Pilot stopped."],
  pilot_fail: ["Das habe ich nicht geschafft.", "I couldn't manage that."],
  pilot_risky: ["Soll ich auf „{v}“ tippen?", "Shall I tap “{v}”?"],
  // Beibringen
  teach_go: ["Okay, zeig es mir. Öffne die App und mach es einmal langsam vor. Dann oben auf FERTIG.", "Okay, show me. Open the app and do it once, slowly. Then press DONE at the top."],
  teach_saved: ["Gelernt: „{v}“ mit {n} Schritten. Sag es einfach, und ich mache es.", "Learned: “{v}” with {n} steps. Just say it and I'll do it."],
  teach_empty: ["Ich habe keine Schritte gesehen. Versuch es nochmal.", "I didn't see any steps. Try again."],
  lessons_none: ["Du hast mir noch nichts beigebracht.", "You haven't taught me anything yet."],
  lessons_list: ["Ich kann: {v}.", "I know how to: {v}."],
  lesson_fail: ["Bei Schritt {n} bin ich hängen geblieben.", "I got stuck at step {n}."],
  // Routinen
  routine_saved: ["Routine „{v}“ gespeichert: {s}.", "Routine “{v}” saved: {s}."],
  routine_bad: ["Diesen Schritt verstehe ich nicht: „{v}“.", "I don't understand this step: “{v}”."],
  routines_none: ["Du hast noch keine Routinen.", "You have no routines yet."],
  routines_list: ["Deine Routinen: {v}.", "Your routines: {v}."],
  routine_deleted: ["Routine „{v}“ gelöscht.", "Routine “{v}” deleted."],
  routine_shows: ["„{v}“ macht: {s}.", "“{v}” does: {s}."],
  // Gedächtnis
  remembered: ["Gemerkt.", "Got it."], forgot: ["Vergessen.", "Forgotten."],
  // Updates
  update_new: ["Neue Version {v} ist da.", "New version {v} is available."], update_none: ["Du hast die neuste Version.", "You have the latest version."],
};

export function t(key, vars = {}) {
  const e = S[key];
  let s = e ? e[lang() === "de" ? 0 : 1] : key;
  for (const [k, v] of Object.entries(vars)) s = s.split("{" + k + "}").join(String(v));
  return s;
}

/** Kleine Hilfe für einmalige Texte: L("Deutsch", "English") */
export const L = (de, en) => (lang() === "de" ? de : en);

export function fmtTime(d) {
  return new Date(d).toLocaleTimeString(lang() === "de" ? "de-CH" : "en-US", { hour: "2-digit", minute: "2-digit" });
}
export function fmtDate(d) {
  return new Date(d).toLocaleDateString(lang() === "de" ? "de-CH" : "en-US", { weekday: "long", day: "numeric", month: "long" });
}
export function fmtDuration(s) {
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  const parts = [];
  if (h) parts.push(h + (lang() === "de" ? (h === 1 ? " Stunde" : " Stunden") : (h === 1 ? " hour" : " hours")));
  if (m) parts.push(m + (lang() === "de" ? (m === 1 ? " Minute" : " Minuten") : (m === 1 ? " minute" : " minutes")));
  if (sec && !h) parts.push(sec + (lang() === "de" ? " Sekunden" : " seconds"));
  return parts.join(" ");
}
