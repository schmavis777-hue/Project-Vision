// Routinen: ein Satz, mehrere Sofortbefehle. „Wenn ich Filmabend sage: Lautstärke 40, Taschenlampe aus und öffne Netflix.“
import { parse, norm, orig } from "./commands.js";

const TRIGGERS = [
  // „Wenn ich nach Hause komme“ → auslösen mit „ich bin zu Hause“ (das Handy merkt es noch nicht selbst)
  [/^(nach hause komme|heimkomme|zu hause ankomme|get home|come home|arrive home)$/, ["ich bin zu hause", "ich bin daheim", "bin zu hause", "i'm home", "im home", "i am home"]],
  [/^(aus dem haus gehe|losgehe|gehe|leave( home)?|leave the house)$/, ["ich gehe", "ich bin weg", "tschüss", "i'm leaving", "im leaving", "bye"]],
  [/^(ins bett gehe|schlafen gehe|go to bed|go to sleep)$/, ["gute nacht", "good night", "goodnight"]],
  [/^(aufwache|aufstehe|wake up|get up)$/, ["guten morgen", "good morning"]],
  [/^(zur arbeit komme|bei der arbeit ankomme|get to work|arrive at work)$/, ["ich bin bei der arbeit", "i'm at work", "im at work"]],
  [/^(ins auto steige|get in the car)$/, ["ich bin im auto", "i'm in the car", "im in the car"]],
];

/** „wenn ich X sage, A, B und C“ / „when I say X, A, B and C“ → {name, phrases, steps} oder {error} */
export function parseDefinition(text) {
  const t = norm(text);
  let m = t.match(/^(?:wenn|sobald) ich (?:„|")?(.+?)(?:"|“)? (?:sage|sag)[,:]?\s+(?:dann\s+|mach\s+|mache\s+)?(.+)$/) ||
          t.match(/^when i say (?:"|“)?(.+?)(?:"|”)?[,:]\s*(?:then\s+)?(.+)$/);
  let phrases = null, name;
  if (m) { name = orig(text, m[1].trim()); phrases = [m[1].trim()]; }
  else if ((m = t.match(/^wenn ich (.+?)[,:]\s+(?:dann\s+)?(.+)$/) || t.match(/^when i (.+?)[,:]\s+(?:then\s+)?(.+)$/))) {
    const trig = TRIGGERS.find(([re]) => re.test(m[1].trim()));
    if (!trig) return null;
    name = m[1].trim(); phrases = trig[1];
  } else return null;
  const parts = m[2].split(/\s*(?:,|;|\bund dann\b|\bdann\b|\bund\b|\band then\b|\bthen\b|\band\b)\s*/).map(s => s.trim()).filter(Boolean);
  const steps = [];
  for (const p of parts) {
    const cmd = parse(p);
    if (!cmd || ["remind", "reply", "pc", "teach", "lessons", "newchat", "stop", "pilot"].includes(cmd.type)) return { error: p };
    steps.push({ text: orig(text, p), cmd });
  }
  if (!steps.length) return { error: m[2] };
  // Android lässt nur eine App im Vordergrund öffnen: Öffnen als letzter Schritt
  steps.sort((a, b) => (a.cmd.type === "open" || a.cmd.type === "settings") - (b.cmd.type === "open" || b.cmd.type === "settings"));
  return { name, phrases, steps };
}

export function find(list, text) {
  const t = norm(text).replace(/^(starte?|run|mach|do)\s+/, "");
  return list.find(r => r.phrases.some(p => norm(p) === t || norm(p) === t.replace(/^(die |the )?routine /, ""))) || null;
}

export function meta(text) {
  const t = norm(text);
  if (/^(was sind meine routinen|welche routinen habe ich|meine routinen|what are my routines|list my routines|my routines)$/.test(t)) return { type: "list" };
  let m;
  if ((m = t.match(/^(?:lösch(?:e)?|entferne|delete|remove) (?:die |the )?(?:routine )?(.+?)(?: routine)?$/))) return { type: "delete", name: m[1] };
  if ((m = t.match(/^(?:was macht|what does) (?:die |the )?(?:routine )?(.+?)(?: routine)?(?: do| machen)?$/))) return { type: "show", name: m[1] };
  return null;
}
