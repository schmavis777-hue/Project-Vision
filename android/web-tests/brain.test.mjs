import test from "node:test";
import assert from "node:assert/strict";

// Speicher und „Android“ für Node nachbauen
const mem = new Map();
globalThis.localStorage = { getItem: k => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, String(v)), removeItem: k => mem.delete(k) };
Object.defineProperty(globalThis, "navigator", { value: { language: "de-CH" }, configurable: true });

const { setNative, native } = await import("../app/src/main/assets/www/js/native.js");
const { store } = await import("../app/src/main/assets/www/js/store.js");
const brain = await import("../app/src/main/assets/www/js/brain.js");
const providers = await import("../app/src/main/assets/www/js/providers.js");
const tools = await import("../app/src/main/assets/www/js/tools.js");
const routines = await import("../app/src/main/assets/www/js/routines.js");
const pilot = await import("../app/src/main/assets/www/js/pilot.js");

/** Fake-Android: Schlüssel, HTTP-Antworten pro Anbieter, Aufrufe protokollieren. */
function fakeAndroid({ keys = {}, replies = {}, calls = [] } = {}) {
  const k = { ...keys };
  setNative({
    async call(m, a = {}) {
      calls.push([m, a]);
      if (m === "keyNames") return Object.keys(k);
      if (m === "keyGet") return k[a.name] ?? null;
      if (m === "keySet") { k[a.name] = a.value; return true; }
      if (m === "gemmaStatus") return { ready: false };
      if (m === "battery") return { percent: 64, charging: true };
      if (m === "remind") return { id: 1 };
      if (m === "http") {
        const host = Object.keys(replies).find(h => a.url.includes(h));
        const queue = replies[host];
        const r = typeof queue?.[0] === "function" ? queue.shift()(a) : queue?.shift();
        if (!r) throw new Error("no reply for " + a.url);
        if (r.status >= 400) return { status: r.status, body: r.body || "" };
        for (const line of r.lines || []) native.emit("http", { rid: a.rid, line });
        return { status: 200, body: r.body || "" };
      }
      return true;
    },
  });
  return calls;
}
const sse = (...chunks) => ({ lines: [...chunks.map(c => "data: " + JSON.stringify({ choices: [{ delta: c }] })), "data: [DONE]"] });

test("Ohne KI: freundliche Einrichtungs-Antwort", async () => {
  fakeAndroid();
  const r = await brain.think({ text: "Hallo", chat: store.newChat() });
  assert.equal(r.source, "none");
  assert.match(r.text, /Schlüssel/);
});

test("Fällt bei 429 auf den nächsten Anbieter zurück und streamt", async () => {
  providers.resetCooldowns();
  store.setSettings({ order: ["groq", "gemini"] });
  fakeAndroid({
    keys: { "ai:groq": "gsk_x", "ai:gemini": "AIza_y" },
    replies: { "api.groq.com": [{ status: 429, body: "rate limit" }], "generativelanguage": [sse({ content: "Hallo " }, { content: "Mavis!" })] },
  });
  const toks = [];
  const r = await brain.think({ text: "Hi", chat: store.newChat(), hooks: { onToken: t => toks.push(t) } });
  assert.equal(r.text, "Hallo Mavis!");
  assert.equal(r.source, "Google Gemini");
  assert.deepEqual(toks, ["Hallo ", "Mavis!"]);
  assert.ok(providers.resting("groq"));
});

test("Werkzeug-Schleife: Akku abfragen und antworten", async () => {
  providers.resetCooldowns();
  store.setSettings({ order: ["groq"] });
  const calls = fakeAndroid({
    keys: { "ai:groq": "gsk_x" },
    replies: { "api.groq.com": [
      sse({ tool_calls: [{ index: 0, id: "c1", function: { name: "phone_control", arguments: '{"action":' } }] },
          { tool_calls: [{ index: 0, function: { arguments: '"battery"}' } }] }),
      a => { const body = JSON.parse(a.body); assert.equal(body.messages.at(-1).role, "tool"); assert.match(body.messages.at(-1).content, /64%/); return sse({ content: "Dein Akku hat 64 Prozent und lädt." }); },
    ] },
  });
  const r = await brain.think({ text: "Wie voll ist mein Akku eigentlich?", chat: store.newChat() });
  assert.equal(r.text, "Dein Akku hat 64 Prozent und lädt.");
  assert.ok(calls.some(([m]) => m === "battery"));
});

test("Gekoppelter PC antwortet zuerst, mit Pinning und Token", async () => {
  providers.resetCooldowns();
  store.setSettings({ linked: { url: "https://192.168.1.20:8766", fp: "ab12", host: "laptop" }, pcFirst: true });
  const calls = fakeAndroid({
    keys: { "pc:token": "tok123", "ai:groq": "gsk_x" },
    replies: { "192.168.1.20": [{ lines: ['data: {"type":"conv","id":"conv9"}', 'data: {"type":"token","text":"Vom PC."}', 'data: {"type":"done"}'] }] },
  });
  const chat = store.newChat();
  const r = await brain.think({ text: "Was läuft?", chat });
  assert.equal(r.text, "Vom PC."); assert.equal(r.source, "pc"); assert.equal(r.conv, "conv9");
  const req = calls.find(([m, a]) => m === "http" && a.url.endsWith("/api/chat"))[1];
  assert.equal(req.pin, "ab12"); assert.equal(req.headers["x-vision-token"], "tok123");
});

test("PC aus → Handy denkt selbst weiter", async () => {
  providers.resetCooldowns();
  store.setSettings({ linked: { url: "https://10.0.0.2:8766", fp: "ff", host: "pc" }, pcFirst: true, order: ["groq"] });
  fakeAndroid({ keys: { "pc:token": "t", "ai:groq": "k" }, replies: { "api.groq.com": [sse({ content: "Hier vom Handy." })] } });
  const src = [];
  const r = await brain.think({ text: "Hallo", chat: store.newChat(), hooks: { onSource: s => src.push(s) } });
  assert.equal(r.text, "Hier vom Handy.");
  assert.deepEqual(src.slice(0, 2), ["pc", "pc-down"]);
  store.setSettings({ linked: null });
});

test("Antworten erfordern ein Ja", async () => {
  const calls = fakeAndroid();
  setNative({ async call(m, a) { calls.push([m, a]); if (m === "notices") return { enabled: true, items: [{ key: "k1", app: "WhatsApp", title: "Lea", text: "Kommst du?", canReply: true }] }; return true; } });
  let asked = "";
  assert.equal(await tools.run("reply_to_message", { to: "Lea", text: "Bin unterwegs" }, { confirm: async q => { asked = q; return false; } }), "Der Nutzer wollte nicht senden.");
  assert.match(asked, /Lea/);
  assert.ok(!calls.some(([m]) => m === "noticeReply"));
  assert.equal(await tools.run("reply_to_message", { to: "Lea", text: "Bin unterwegs" }, { confirm: async () => true }), "Gesendet.");
});

test("Rechnen ohne eval", () => {
  assert.equal(tools.calculate("80*0.15"), 12);
  assert.equal(tools.calculate("(2+3)^2 - 4/2"), 23);
  assert.throws(() => tools.calculate("alert(1)"));
});

test("Routinen", () => {
  const r = routines.parseDefinition("Wenn ich Filmabend sage: öffne Netflix, Lautstärke 30 und Taschenlampe aus");
  assert.equal(r.name, "Filmabend");
  assert.deepEqual(r.steps.map(s => s.cmd.type), ["volume", "torch", "open"]);   // Öffnen zuletzt
  assert.equal(routines.find([r], "filmabend"), r);
  const home = routines.parseDefinition("Wenn ich nach Hause komme, Taschenlampe an und Lautstärke 20");
  assert.ok(routines.find([home], "Ich bin zu Hause"));
  assert.deepEqual(routines.parseDefinition("Wenn ich Party sage: tanz für mich"), { error: "tanz für mich" });
  assert.deepEqual(routines.meta("Was sind meine Routinen?"), { type: "list" });
  assert.deepEqual(routines.meta("Lösche die Routine Filmabend"), { type: "delete", name: "filmabend" });
});

test("Pilot: Bildschirm kompakt, Aktion lesen, Riskantes erkennen", () => {
  const s = pilot.compact({ nodes: [{ id: 1, c: "Button", k: 1, t: "Senden" }, { id: 2, c: "EditText", e: 1, h: "Nachricht" }, { id: 3, c: "EditText", e: 1, p: 1, t: "••••" }] });
  assert.match(s, /1: Button \{tap\} Senden/); assert.match(s, /2: EditText \{edit\} \[Nachricht\]/); assert.match(s, /\{edit,password\}/);
  assert.deepEqual(pilot.parseAction('Klar: {"action":"tap","id":1}'), { action: "tap", id: 1 });
  assert.ok(pilot.RISKY.test("Jetzt kaufen")); assert.ok(pilot.RISKY.test("Send")); assert.ok(!pilot.RISKY.test("Einstellungen"));
});

test("Pilot fragt vor riskantem Tippen", async () => {
  const acts = [];
  setNative({ async call(m, a) {
    if (m === "pilotStatus") return { enabled: true, connected: true };
    if (m === "pilotScreen") return { pkg: "com.whatsapp", app: "WhatsApp", nodes: [{ id: 4, c: "Button", k: 1, t: "Senden" }] };
    if (m === "pilotAct") { acts.push(a); return { ok: true }; }
    return true;
  } });
  const answers = ['{"action":"tap","id":4,"say":"Sende"}'];
  const res = await pilot.run("Schick Lea Hallo", { ask: async () => answers.shift() ?? '{"action":"done"}', confirm: async () => false });
  assert.deepEqual(res, { ok: false, reason: "declined" });
  assert.equal(acts.length, 0);
});
