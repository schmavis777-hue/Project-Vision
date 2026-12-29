import test from "node:test";
import assert from "node:assert/strict";
import { parse, parseClock, parseDuration, parseWhen } from "../app/src/main/assets/www/js/commands.js";

const at = (d, h, m) => d.getHours() === h && d.getMinutes() === m;

test("Uhrzeiten", () => {
  assert.deepEqual(parseClock("um 7:30"), { h: 7, m: 30 });
  assert.deepEqual(parseClock("halb 8"), { h: 7, m: 30 });
  assert.deepEqual(parseClock("viertel nach 7"), { h: 7, m: 15 });
  assert.deepEqual(parseClock("viertel vor 8"), { h: 7, m: 45 });
  assert.deepEqual(parseClock("5.30 pm"), { h: 17, m: 30 });
  assert.deepEqual(parseClock("at 12 am"), { h: 0, m: 0 });
  assert.deepEqual(parseClock("um 7 uhr abends"), { h: 19, m: 0 });
  assert.deepEqual(parseClock("19 uhr 45"), { h: 19, m: 45 });
  assert.equal(parseClock("in 10 minuten"), null);
});

test("Dauer", () => {
  assert.equal(parseDuration("10 minuten"), 600);
  assert.equal(parseDuration("1 stunde 20 minuten"), 4800);
  assert.equal(parseDuration("eine halbe stunde"), 1800);
  assert.equal(parseDuration("90 seconds"), 90);
  assert.equal(parseDuration("zwei minuten"), 120);
});

test("Erinnerungs-Zeitpunkt", () => {
  const now = new Date(2026, 11, 29, 19, 0);
  assert.equal(parseWhen("in 20 minuten", now).getTime(), now.getTime() + 20 * 60000);
  const a = parseWhen("morgen um 8", now); assert.ok(at(a, 8, 0) && a.getDate() === 30);
  const b = parseWhen("um 17 uhr", now); assert.ok(at(b, 17, 0) && b.getDate() === 30);   // schon vorbei → morgen
  const c = parseWhen("at 9 pm", now); assert.ok(at(c, 21, 0) && c.getDate() === 29);
  const d = parseWhen("tomorrow at 5.30 pm", now); assert.ok(at(d, 17, 30) && d.getDate() === 30);
});

test("Sofortbefehle Deutsch", () => {
  assert.deepEqual(parse("Öffne WhatsApp"), { type: "open", app: "whatsapp" });
  assert.deepEqual(parse("Stell einen Wecker auf 7:30"), { type: "alarm", hour: 7, minute: 30, label: "" });
  assert.deepEqual(parse("Weck mich um halb 7"), { type: "alarm", hour: 6, minute: 30, label: "" });
  assert.deepEqual(parse("Timer für 10 Minuten"), { type: "timer", seconds: 600 });
  assert.deepEqual(parse("Taschenlampe an"), { type: "torch", on: true });
  assert.deepEqual(parse("Mach die Taschenlampe aus"), { type: "torch", on: false });
  assert.deepEqual(parse("Lautstärke 40"), { type: "volume", percent: 40 });
  assert.deepEqual(parse("leiser"), { type: "volume", step: "down" });
  assert.deepEqual(parse("Nächstes Lied"), { type: "media", action: "next" });
  assert.deepEqual(parse("Wie viel Akku habe ich?"), { type: "battery" });
  assert.deepEqual(parse("Öffne die WLAN Einstellungen"), { type: "settings", page: "wifi" });
  assert.deepEqual(parse("Ruf 079 123 45 67 an"), { type: "dial", number: "0791234567" });
  assert.deepEqual(parse("Lies meine Benachrichtigungen"), { type: "notices" });
  assert.deepEqual(parse("Hab ich Nachrichten von Lea?"), { type: "notices", from: "lea" });
  assert.deepEqual(parse("Antworte Lea, dass ich unterwegs bin"), { type: "reply", to: "lea", text: "ich unterwegs bin" });
  assert.deepEqual(parse("Wie wird das Wetter morgen in Zürich"), { type: "weather", city: "zürich", day: 1 });
  assert.deepEqual(parse("Morgenbriefing für Bern"), { type: "brief", city: "bern" });
  assert.deepEqual(parse("Öffne Spotify auf dem PC"), { type: "pc", text: "öffne spotify" });
  assert.deepEqual(parse("Lass mich dir zeigen wie man den Dunkelmodus einschaltet"), { type: "teach", name: "den dunkelmodus einschaltet" });
  assert.deepEqual(parse("Neuer Chat"), { type: "newchat" });
  const r = parse("Erinnere mich in 20 Minuten an den Tee");
  assert.equal(r.type, "remind"); assert.equal(r.text, "den Tee");
  const r2 = parse("Erinnere mich morgen um 8 daran, Mama anzurufen");
  assert.equal(r2.type, "remind"); assert.equal(r2.text, "Mama anzurufen");
});

test("Sofortbefehle Englisch", () => {
  assert.deepEqual(parse("Set an alarm for 7:30 am"), { type: "alarm", hour: 7, minute: 30, label: "" });
  assert.deepEqual(parse("Set a timer for 10 minutes"), { type: "timer", seconds: 600 });
  assert.deepEqual(parse("Turn on the flashlight"), { type: "torch", on: true });
  assert.deepEqual(parse("volume 40"), { type: "volume", percent: 40 });
  assert.deepEqual(parse("What's my battery?"), { type: "battery" });
  assert.deepEqual(parse("Any messages from Ravi?"), { type: "notices", from: "ravi" });
  assert.deepEqual(parse("Reply to Ravi that I'm on my way"), { type: "reply", to: "ravi", text: "I'm on my way" });
  assert.deepEqual(parse("Will it rain tomorrow?"), { type: "weather", city: "", day: 1, rain: true });
  assert.deepEqual(parse("Open WhatsApp"), { type: "open", app: "whatsapp" });
  const r = parse("Remind me to call Mom at 5 pm");
  assert.equal(r.type, "remind"); assert.equal(r.text, "call Mom"); assert.equal(new Date(r.at).getHours(), 17);
});

test("Normale Fragen sind keine Sofortbefehle", () => {
  for (const q of ["Wer hat das Spiel gestern gewonnen?", "Erklär mir Photosynthese", "Was ist 15% von 80?",
                   "Schreib ein Gedicht über den Herbst", "What is the capital of Peru?"]) assert.equal(parse(q), null, q);
});
