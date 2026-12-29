// Vision für Android – Steuerung der Oberfläche.
import { native, http, isApp } from "./native.js";
import { store } from "./store.js";
import { t, L, lang, speechLang, fmtTime, fmtDate, fmtDuration } from "./i18n.js";
import * as commands from "./commands.js";
import * as routines from "./routines.js";
import * as brain from "./brain.js";
import * as providers from "./providers.js";
import * as web from "./web.js";
import * as pilot from "./pilot.js";
import { createOrb } from "./orb.js";
import { openSettings, openChats, openOnboarding, openKeys, linkWithCode, refreshSource } from "./sheets.js";

const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

const ui = {
  orb: createOrb($("#orb")),
  busy: false,
  listening: false,
  speaking: 0,
  abort: null,
  call: false,       // Gesprächsmodus: nach jeder Antwort wieder zuhören
  confirmCb: null,
};
export { ui };

// ------------------------------------------------------------------ kleine Helfer
export function toast(text, ms = 2600) {
  const el = $("#toast"); el.textContent = text; el.classList.add("show");
  clearTimeout(toast.t); toast.t = setTimeout(() => el.classList.remove("show"), ms);
}

function setState(s, text) {
  ui.orb.set(s);
  $("#state").textContent = text ?? t({ idle: "ready", listening: "listening", thinking: "thinking", speaking: "speaking", tool: "tool", offline: "offline", error: "ready" }[s] || "ready");
  updateSend();
}

const ICONS = {
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
  send: '<path d="M4 12 20 4l-6 16-3-7z"/>',
  stop: '<rect x="7" y="7" width="10" height="10" rx="1.5"/>',
};
function updateSend() {
  const b = $("#send"), hasText = $("#input").value.trim().length > 0;
  const mode = ui.busy || ui.speaking ? "stop" : ui.listening ? "listen" : hasText ? "send" : "mic";
  b.className = mode === "stop" ? "stop" : mode === "listen" ? "listen" : "";
  $("#sendIcon").innerHTML = ICONS[mode === "listen" ? "mic" : mode];
}

function md(text) {
  let h = esc(text);
  h = h.replace(/```([\s\S]*?)```/g, (_, c) => `<code>${c.trim()}</code>`)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/(^|\s)\*([^*\n]+)\*/g, "$1<i>$2</i>")
    .replace(/^#{1,4}\s*(.+)$/gm, "<b>$1</b>")
    .replace(/\[([^\]]+)\]\((https:\/\/[^)\s]+)\)/g, '<a href="$2">$1</a>')
    .replace(/(^|[\s(])(https:\/\/[^\s)<]+)/g, '$1<a href="$2">$2</a>');
  return h;
}

// ------------------------------------------------------------------ Chat-Anzeige
let chat = store.ensureChat();
export function currentChat() { return chat; }
export function switchChat(id) { store.setCurrent(id); chat = store.ensureChat(); renderLog(); }
export function newChat() { chat = store.newChat(); renderLog(); }

function addBubble(role, text, extra = {}) {
  document.body.classList.add("chatting");
  const el = document.createElement("div");
  el.className = "msg " + (role === "user" ? "user" : "bot") + (extra.err ? " err" : "");
  el.innerHTML = (extra.img ? `<img src="${extra.img}">` : "") + `<span class="body">${role === "user" ? esc(text) : md(text)}</span>` +
    (extra.src ? `<span class="src">${esc(extra.src)}</span>` : "");
  $("#log").appendChild(el);
  $("#log").scrollTop = $("#log").scrollHeight;
  return el;
}

function renderLog() {
  $("#log").innerHTML = "";
  const msgs = chat.messages.slice(-60);
  document.body.classList.toggle("chatting", msgs.length > 0);
  for (const m of msgs) addBubble(m.role, m.text, { src: m.src, img: m.img });
  if (!msgs.length) document.body.classList.remove("chatting");
  renderChips();
}

function renderChips() {
  const c = $("#chips");
  const list = lang() === "de"
    ? ["Wie wird das Wetter morgen?", "Stell einen Wecker auf 7:00", "Lies meine Benachrichtigungen", "Was gibt es Neues?", "Morgenbriefing", "Taschenlampe an"]
    : ["Will it rain tomorrow?", "Set an alarm for 7:00", "Read my notifications", "What's in the news?", "Morning brief", "Turn on the flashlight"];
  c.innerHTML = list.map(x => `<button>${esc(x)}</button>`).join("");
  c.querySelectorAll("button").forEach(b => b.onclick = () => handle(b.textContent));
}

function remember(role, text, extra = {}) { store.addMessage(chat.id, { role, text, ...extra }); chat = store.ensureChat(); }

// ------------------------------------------------------------------ Sprechen
let speakSeq = 0;
const speakWaiters = new Map();
native.on("tts", d => {
  if (d.type === "start") { ui.speaking = Math.max(ui.speaking, 1); if (!ui.busy) setState("speaking"); }
  if (d.type === "done") {
    const w = speakWaiters.get(d.uid); if (w) { speakWaiters.delete(d.uid); w(); }
    if (!speakWaiters.size) { ui.speaking = 0; if (!ui.busy && !ui.listening) setState("idle"); afterSpeech(); }
  }
});

export function speak(text, { flush = false } = {}) {
  const s = store.settings();
  const clean = String(text).replace(/```[\s\S]*?```/g, " ").replace(/https?:\/\/\S+/g, "").replace(/[*_#`>|]/g, "").replace(/\s+/g, " ").trim();
  if (!clean) return Promise.resolve();
  const uid = "u" + (++speakSeq);
  ui.speaking++;
  updateSend();
  const p = new Promise(r => speakWaiters.set(uid, r));
  native.call("speak", { text: clean, lang: speechLang(), rate: s.rate, pitch: s.pitch, voice: s.voice, uid, flush });
  return p;
}

export function stopSpeaking() {
  native.call("speakStop");
  for (const w of speakWaiters.values()) w();
  speakWaiters.clear();
  ui.speaking = 0;
  updateSend();
}

function afterSpeech() {
  if (ui.call && !ui.busy && !ui.confirmCb) setTimeout(() => { if (ui.call && !ui.busy && !ui.speaking && !ui.listening) listen(); }, 350);
}

// ------------------------------------------------------------------ Zuhören
let sttHandler = null;
native.on("stt", d => sttHandler?.(d));

export function listen({ forConfirm = false } = {}) {
  if (ui.listening) { native.call("listenStop"); return; }
  stopSpeaking();
  ui.listening = true;
  setState("listening");
  $("#live").textContent = "";
  let got = "";
  sttHandler = d => {
    if (d.type === "level") ui.orb.level((d.db + 2) / 12);
    else if (d.type === "partial") { got = d.text; $("#live").textContent = d.text; $("#input").placeholder = d.text || t("placeholder"); }
    else if (d.type === "final" || d.type === "error") {
      ui.listening = false; sttHandler = null;
      $("#input").placeholder = t("placeholder");
      const text = d.type === "final" ? d.text : got;
      setState("idle");
      if (d.type === "error" && !text) {
        if (d.error === "no-permission") toast(L("Vision braucht das Mikrofon. Erlaube es in den Einstellungen.", "Vision needs the microphone. Allow it in settings."));
        else if (d.error === "no-service") toast(L("Keine Spracherkennung auf diesem Handy. Installiere „Speech Recognition & Synthesis“ von Google.", "No speech recognition on this phone. Install Google's “Speech Recognition & Synthesis”."), 5000);
        if (ui.call && d.error !== "no-permission" && d.error !== "no-service") { if (++listen.misses < 3) return setTimeout(() => listen(), 300); ui.call = false; updateCall(); }
        listen.misses = 0;
        return;
      }
      listen.misses = 0;
      if (text?.trim()) {
        if (forConfirm || ui.confirmCb) return answerConfirm(text);
        handle(text, { voice: true });
      }
    }
  };
  native.call("listen", { lang: speechLang(), long: ui.call });
}
listen.misses = 0;

// ------------------------------------------------------------------ Bestätigen (Ja/Nein, auch per Stimme)
const YES = /^(ja|jawohl|jo|yes|yeah|yep|ok|okay|klar|mach( das| es)?|do it|send( it)?|senden|bitte|sicher|sure|genau)\b/i;
const NO = /^(nein|nee|no|nope|stopp?|abbrechen|cancel|lieber nicht|lass es|don'?t)\b/i;

export function confirm(question, { send = false, voice = ui.lastVoice } = {}) {
  return new Promise(resolve => {
    $("#confirmText").textContent = question;
    $("#confirmYes").textContent = send ? t("send_it") : t("do_it");
    $("#confirmNo").textContent = t("no");
    $("#confirm").classList.remove("hidden");
    const done = v => { clearTimeout(timer); ui.confirmCb = null; $("#confirm").classList.add("hidden"); resolve(v); };
    ui.confirmCb = done;
    const timer = setTimeout(() => done(false), 60000);   // Frage verfällt nach einer Minute
    native.call("vibrate", { ms: 30 });
    if (voice) speak(question).then(() => { if (ui.confirmCb === done) listen({ forConfirm: true }); });
  });
}
function answerConfirm(text) {
  const cb = ui.confirmCb; if (!cb) return;
  if (YES.test(text.trim())) cb(true);
  else if (NO.test(text.trim())) cb(false);
  else { cb(false); handle(text, { voice: true }); }   // etwas anderes gesagt: Frage fällt weg
}
$("#confirmYes").onclick = () => ui.confirmCb?.(true);
$("#confirmNo").onclick = () => ui.confirmCb?.(false);

// ------------------------------------------------------------------ Antworten (Text + Stimme)
async function reply(text, { voice, src = "", err = false } = {}) {
  addBubble("bot", text, { src, err });
  remember("assistant", text, { src });
  if (voice || store.settings().speak) await speak(text);
}

// ------------------------------------------------------------------ Eingabe verarbeiten
export async function handle(text, { voice = false, images = [], forcePc = false } = {}) {
  text = String(text || "").trim();
  if (!text && !images.length) return;
  if (ui.confirmCb) { answerConfirm(text); return; }
  ui.lastVoice = voice;
  stopSpeaking();
  addBubble("user", text || "📷", { img: images[0] });
  remember("user", text || "📷");
  $("#input").value = ""; autosize();

  try {
    // 1) Routinen
    const rm = routines.meta(text);
    if (rm) return await routineMeta(rm, voice);
    const def = routines.parseDefinition(text);
    if (def) return await defineRoutine(def, voice);
    const r = routines.find(store.routines(), text);
    if (r && !images.length) return await runRoutine(r, voice);

    // 2) Beigebrachte Aufgaben
    const lesson = store.lessons().find(l => commands.norm(l.name) === commands.norm(text).replace(/^(mach|do|bitte)\s+/, ""));
    if (lesson && !images.length) return await runLesson(lesson, voice);

    // 3) Sofortbefehle
    const cmd = images.length ? null : commands.parse(text);
    if (cmd && cmd.type !== "pc") {
      const said = await runCommand(cmd, voice);
      if (said !== undefined) { if (said) await reply(said, { voice, src: L("SOFORT", "INSTANT") }); return; }
    }

    // 4) KI
    await think(cmd?.type === "pc" ? cmd.text : text, { voice, images, forcePc: forcePc || cmd?.type === "pc" });
  } catch (e) {
    console.error(e);
    await reply("⚠ " + (e.message || e), { voice, err: true });
  } finally {
    if (!ui.busy && !ui.speaking && !ui.listening) setState("idle");
  }
}

async function think(text, { voice, images, forcePc }) {
  ui.busy = true;
  setState("thinking");
  const bubble = addBubble("bot", "");
  const body = bubble.querySelector(".body");
  let full = "", spoken = "", source = "";
  const ctl = new AbortController(); ui.abort = ctl;
  const talk = voice || store.settings().speak;
  const tools = document.createElement("div"); tools.className = "tools"; bubble.appendChild(tools);
  try {
    const res = await brain.think({
      text, images, chat, forcePc, channel: voice ? "voice" : "chat",
      hooks: {
        signal: ctl.signal,
        onToken(tok) {
          if (!full) setState(talk ? "speaking" : "thinking");
          full += tok; body.innerHTML = md(brain.stripThink(full));
          $("#log").scrollTop = $("#log").scrollHeight;
          if (talk) {
            const rest = brain.stripThink(full).slice(spoken.length);
            const m = rest.match(/^([\s\S]*?[.!?…:])(\s|$)/);
            if (m && m[1].length > 30) { speak(m[1]); spoken += m[0]; }
          }
        },
        onTool(label) { setState("tool", label); const s = document.createElement("span"); s.textContent = label; tools.appendChild(s); },
        onSource(name) { source = name; if (name === "pc-down") toast(t("pc_down")); refreshSource(name); },
        confirm: (q, o) => confirm(q, { ...o, voice: talk }),
        pilot: goal => runPilot(goal, { voice: talk }),
      },
    });
    const finalText = res.text || (full ? brain.stripThink(full) : "");
    body.innerHTML = md(finalText);
    const srcLabel = res.source === "pc" ? (store.settings().linked?.host || "PC") : res.source;
    if (res.source !== "error" && res.source !== "none") bubble.insertAdjacentHTML("beforeend", `<span class="src">${esc(String(srcLabel).toUpperCase())}</span>`);
    else bubble.classList.add("err");
    if (res.conv) store.setChatField(chat.id, "pcConv", res.conv);
    remember("assistant", finalText, { src: srcLabel });
    if (talk) { const rest = finalText.slice(spoken.length).trim(); if (rest) speak(rest); }
    if (res.source === "none" && !think.setupShown) { think.setupShown = true; setTimeout(() => openOnboarding(), 800); }
  } finally {
    ui.busy = false; ui.abort = null;
    if (!ui.speaking) setState("idle"); else setState("speaking");
  }
}

// ------------------------------------------------------------------ Sofortbefehle ausführen
async function runCommand(cmd, voice) {
  const s = store.settings();
  switch (cmd.type) {
    case "stop": stopSpeaking(); ui.abort?.abort(); ui.call = false; updateCall(); return "";
    case "newchat": newChat(); return t("new_chat");
    case "time": return t("time_now", { v: fmtTime(Date.now()) });
    case "date": return t("date_now", { v: fmtDate(Date.now()) });
    case "battery": { const b = await native.call("battery"); return t("battery", { v: b.percent, c: b.charging ? t("charging") : "" }); }
    case "torch": return (await native.call("torch", { on: cmd.on })) ? t(cmd.on ? "torch_on" : "torch_off") : t("no_torch");
    case "volume": { const r = await native.call("volume", cmd.percent != null ? { percent: cmd.percent } : { step: cmd.step }); return cmd.percent != null ? t("volume", { v: r.percent }) : ""; }
    case "media": await native.call("media", { action: cmd.action }); return "";
    case "open": {
      const r = await native.call("openApp", { name: cmd.app });
      return r.ok ? t("opened", { v: r.label }) : (await hasAI() ? undefined : t("no_app", { v: cmd.app }));
    }
    case "settings": await native.call("settings", { page: cmd.page }); return t("settings_open");
    case "alarm": {
      await native.call("alarm", { hour: cmd.hour, minute: cmd.minute, label: cmd.label });
      return t("alarm_set", { v: String(cmd.hour).padStart(2, "0") + ":" + String(cmd.minute).padStart(2, "0") });
    }
    case "timer": await native.call("timer", { seconds: cmd.seconds, label: "" }); return t("timer_set", { v: fmtDuration(cmd.seconds) });
    case "remind": {
      await native.call("remind", { at: cmd.at, text: cmd.text });
      const d = new Date(cmd.at), now = new Date();
      const same = d.toDateString() === now.toDateString();
      const tom = new Date(now); tom.setDate(now.getDate() + 1);
      const w = same ? t("today_at", { t: fmtTime(d) }) : d.toDateString() === tom.toDateString() ? t("tomorrow_at", { t: fmtTime(d) }) : t("at_time", { d: fmtDate(d), t: fmtTime(d) });
      return t("remind_set", { w, v: cmd.text });
    }
    case "dial": await native.call("dial", { number: cmd.number }); return t("dialing", { v: cmd.number.replace(/(\d{3})(?=\d)/g, "$1 ") });
    case "notices": return await readNotices(cmd);
    case "reply": return await replyNotice(cmd, voice);
    case "weather": {
      const city = cmd.city || s.city;
      if (!city) return t("weather_city");
      if (cmd.city && !s.city) store.setSettings({ city: cmd.city });
      const w = await web.weather(city, 3);
      if (!w) return L(`Ich finde ${city} nicht.`, `I can't find ${city}.`);
      if (!cmd.day && !cmd.rain) return t("weather_now", { city: w.city, temp: w.now.temp, desc: w.now.desc }) + " " +
        t("weather_day", { day: t("today"), city: w.city, desc: w.days[0].desc, min: w.days[0].min, max: w.days[0].max, rain: w.days[0].rain });
      const d = w.days[cmd.day] || w.days[0];
      return t("weather_day", { day: t(["today", "tomorrow", "aftertomorrow"][cmd.day] || "today"), city: w.city, desc: d.desc, min: d.min, max: d.max, rain: d.rain });
    }
    case "brief": return await morningBrief(cmd.city, voice);
    case "teach": return await teach(cmd.name, voice);
    case "lessons": { const l = store.lessons(); return l.length ? t("lessons_list", { v: l.map(x => x.name).join(", ") }) : t("lessons_none"); }
    case "pilot": { await runPilot(cmd.goal, { voice, standalone: true }); return ""; }
    default: return undefined;
  }
}

async function hasAI() {
  return !!(await brain.pcLink()) || (await providers.available(store.settings())).length > 0 || await brain.gemmaReady();
}

// ------------------------------------------------------------------ Benachrichtigungen
async function readNotices(cmd) {
  const r = await native.call("notices", { app: cmd.app || "", from: cmd.from || "" });
  if (!r.enabled) { await native.call("noticeAccess", { open: true }); return t("notices_need"); }
  const items = r.items || [];
  if (!items.length) return cmd.from ? t("notices_none_from", { v: cmd.from }) : t("notices_none");
  const top = items.slice(0, 5);
  return (items.length > 1 ? t("notices_head", { n: items.length }) + "\n" : "") +
    top.map(n => t("notice_item", { app: n.app, title: n.title, text: n.text.slice(0, 220) })).join("\n");
}

async function replyNotice(cmd, voice) {
  const r = await native.call("notices", { from: cmd.to });
  if (!r.enabled) { await native.call("noticeAccess", { open: true }); return t("notices_need"); }
  const n = (r.items || []).find(x => x.canReply);
  if (!n) return t("reply_none", { v: cmd.to });
  const ok = await confirm(t("reply_q", { to: `${n.title} (${n.app})`, v: cmd.text }), { send: true, voice });
  if (!ok) return t("dropped");
  return (await native.call("noticeReply", { key: n.key, text: cmd.text })) ? t("reply_sent") : t("reply_fail");
}

// ------------------------------------------------------------------ Morgenbriefing (geht auch ohne KI)
async function morningBrief(city, voice) {
  const s = store.settings();
  if (city) store.setSettings({ city });
  const place = city || s.city;
  setState("tool", L("Briefing", "Briefing"));
  const [w, headlines, rem] = await Promise.all([
    place ? web.weather(place, 1).catch(() => null) : null,
    web.news("").catch(() => []),
    native.call("reminders").catch(() => []),
  ]);
  const today = rem.filter(r => new Date(r.at).toDateString() === new Date().toDateString());
  const h = new Date().getHours();
  const greet = t(h < 11 ? "greet_m" : h < 18 ? "greet_d" : "greet_e") + (s.name ? ", " + s.name : "") + ".";
  const parts = [greet, `${fmtDate(Date.now())}, ${fmtTime(Date.now())}.`];
  if (w) parts.push(t("weather_day", { day: t("today"), city: w.city, desc: w.days[0].desc, min: w.days[0].min, max: w.days[0].max, rain: w.days[0].rain }));
  else if (!place) parts.push(L("Sag „Morgenbriefing für Zürich“, dann kenne ich deinen Ort.", "Say “morning brief for London” so I know your town."));
  if (today.length) parts.push(L("Heute: ", "Today: ") + today.map(r => `${fmtTime(r.at)} ${r.text}`).join(", ") + ".");
  if (headlines.length) {
    const titles = headlines.slice(0, 4).map(n => n.title.replace(/ - [^-]+$/, ""));
    if (await hasAI()) {
      try {
        const sum = await brain.ask(L("Fasse diese Schlagzeilen in 2-3 kurzen gesprochenen Sätzen auf Deutsch zusammen:\n", "Summarise these headlines in 2-3 short spoken sentences:\n") + titles.join("\n"));
        if (sum) { parts.push(sum); return parts.join("\n"); }
      } catch {}
    }
    parts.push(L("Schlagzeilen: ", "Headlines: ") + titles.join(" · "));
  }
  return parts.join("\n");
}

// ------------------------------------------------------------------ Routinen
async function routineMeta(m, voice) {
  const list = store.routines();
  if (m.type === "list") return reply(list.length ? t("routines_list", { v: list.map(r => r.name).join(", ") }) : t("routines_none"), { voice });
  const r = routines.find(list, m.name);
  if (!r) return reply(t("routines_none"), { voice });
  if (m.type === "delete") { store.saveRoutines(list.filter(x => x !== r && x.name !== r.name)); return reply(t("routine_deleted", { v: r.name }), { voice }); }
  return reply(t("routine_shows", { v: r.name, s: r.steps.map(x => x.text).join(", ") }), { voice });
}
async function defineRoutine(def, voice) {
  if (def.error) return reply(t("routine_bad", { v: def.error }), { voice });
  store.saveRoutines([...store.routines().filter(r => r.name !== def.name), def]);
  return reply(t("routine_saved", { v: def.name, s: def.steps.map(x => x.text).join(", ") }), { voice });
}
async function runRoutine(r, voice) {
  const said = [];
  for (const st of r.steps) { const x = await runCommand(st.cmd, false); if (x) said.push(x); }
  return reply(said.join(" ") || "✓", { voice, src: L("ROUTINE", "ROUTINE") });
}

// ------------------------------------------------------------------ Pilot & Beibringen
async function runPilot(goal, { voice, standalone = false } = {}) {
  const st = await native.call("pilotStatus");
  if (!st.enabled || !st.connected) {
    if (standalone) { await reply(t("pilot_need"), { voice }); openSettings("pilot"); }
    return "Pilot ist nicht eingeschaltet. Der Nutzer muss ihn unter Einstellungen → Pilot einschalten.";
  }
  $("#pilotBtn").classList.add("on");
  try {
    const res = await pilot.run(goal, {
      ask: (p, o) => brain.ask(p, o),
      confirm: label => confirm(t("pilot_risky", { v: label }), { voice }),
      onStep: say => setState("tool", say.slice(0, 40)),
      signal: ui.abort?.signal,
    });
    native.call("vibrate", { ms: 60 });
    const msg = res.ok ? (res.say || t("pilot_done")) : res.reason === "blocked" ? t("pilot_blocked") : res.reason === "stopped" ? t("pilot_stopped")
      : res.reason === "declined" ? t("dropped") : (res.say || t("pilot_fail"));
    if (standalone) await reply(msg, { voice, src: "PILOT" });
    return msg;
  } finally {
    $("#pilotBtn").classList.remove("on");
  }
}

async function teach(name, voice) {
  const st = await native.call("pilotStatus");
  if (!st.enabled || !st.connected) { setTimeout(() => openSettings("pilot"), 600); return t("pilot_need"); }
  const r = await native.call("teachStart", { name });
  if (!r.ok) return t("pilot_need");
  teach.pending = name;
  if (voice) await speak(t("teach_go"));
  return voice ? "" : t("teach_go");
}
native.on("teach", async d => {
  if (d.type !== "done" || !teach.pending) return;
  const name = teach.pending; teach.pending = null;
  const steps = d.steps || [];
  if (!steps.length) return reply(t("teach_empty"), { voice: ui.lastVoice });
  store.saveLessons([...store.lessons().filter(l => l.name !== name), { name, steps, created: Date.now() }]);
  reply(t("teach_saved", { v: name, n: steps.length }), { voice: ui.lastVoice });
});
async function runLesson(lesson, voice) {
  setState("tool", lesson.name);
  const r = await native.call("teachRun", { steps: lesson.steps });
  return reply(r.ok ? t("pilot_done") : t("lesson_fail", { n: r.step || "?" }), { voice, src: L("GELERNT", "TAUGHT") });
}
native.on("pilot", d => { if (d.type === "stopped") { $("#pilotBtn").classList.remove("on"); ui.abort?.abort(); } });

// ------------------------------------------------------------------ Kamera & QR
let camStream = null, camMode = "ask", qrTimer = 0;
export async function openCamera(mode = "ask") {
  camMode = mode;
  $("#cam").classList.toggle("qr", mode === "qr");
  $("#camTitle").textContent = mode === "qr" ? L("QR-CODE DES PCS", "PC QR CODE") : L("KAMERA", "CAMERA");
  const chips = lang() === "de" ? ["Was ist das?", "Übersetze das", "Lies das vor", "Erkläre das", "Was kostet das ungefähr?"]
    : ["What is this?", "Translate this", "Read this out", "Explain this", "Roughly what does this cost?"];
  $("#camChips").innerHTML = chips.map(c => `<button>${esc(c)}</button>`).join("");
  $("#camChips").querySelectorAll("button").forEach(b => b.onclick = () => shoot(b.textContent));
  $("#cam").classList.remove("hidden");
  try {
    camStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment", width: { ideal: 1280 } }, audio: false });
    $("#video").srcObject = camStream;
    if (mode === "qr") scanLoop();
  } catch {
    closeCamera();
    toast(L("Kein Zugriff auf die Kamera.", "No access to the camera."));
  }
}
function closeCamera() {
  clearTimeout(qrTimer);
  camStream?.getTracks().forEach(tr => tr.stop()); camStream = null;
  $("#cam").classList.add("hidden");
}
$("#camClose").onclick = closeCamera;
$("#camShoot").onclick = () => shoot("");

function grab(max = 1024) {
  const v = $("#video");
  const scale = Math.min(1, max / Math.max(v.videoWidth, v.videoHeight));
  const c = document.createElement("canvas");
  c.width = Math.round(v.videoWidth * scale); c.height = Math.round(v.videoHeight * scale);
  c.getContext("2d").drawImage(v, 0, 0, c.width, c.height);
  return c;
}
function shoot(question) {
  if (!camStream) return;
  const img = grab().toDataURL("image/jpeg", 0.82);
  closeCamera();
  handle(question || L("Was siehst du?", "What do you see?"), { images: [img] });
}
function scanLoop() {
  if (!camStream || camMode !== "qr") return;
  const v = $("#video");
  if (v.videoWidth && globalThis.jsQR) {
    const c = grab(800);
    const data = c.getContext("2d").getImageData(0, 0, c.width, c.height);
    const code = globalThis.jsQR(data.data, data.width, data.height, { inversionAttempts: "dontInvert" });
    if (code?.data) {
      if (code.data.startsWith("VISION-")) { closeCamera(); linkWithCode(code.data); return; }
      toast(L("Das ist nicht der Vision-Code. Am PC: Handy-Seite → App-Code.", "That's not the Vision code. On the PC: phone page → app code."));
    }
  }
  qrTimer = setTimeout(scanLoop, 280);
}

// ------------------------------------------------------------------ Gesprächsmodus & Wake-Word
export function updateCall() { $("#send").dataset.call = ui.call ? "1" : ""; native.call("keepAwake", { on: ui.call }); }

let wakeOn = false;
function wakeLoop() {
  if (!store.settings().wake || document.hidden || ui.busy || ui.speaking || ui.listening || ui.call || ui.confirmCb || !$("#sheet").classList.contains("hidden")) {
    wakeOn = false; return;
  }
  wakeOn = true;
  ui.listening = true;
  sttHandler = d => {
    if (d.type !== "final" && d.type !== "error") return;
    ui.listening = false; sttHandler = null;
    const m = d.type === "final" && d.text.match(/\bvision\b[,.!]?\s*(.*)$/i);
    if (m) { native.call("vibrate", { ms: 30 }); if (m[1].trim()) handle(m[1], { voice: true }); else listen(); }
    setTimeout(wakeLoop, d.type === "error" ? 900 : 200);
  };
  native.call("listen", { lang: speechLang(), long: true });
}
export function restartWake() { if (store.settings().wake && !wakeOn) wakeLoop(); }

// ------------------------------------------------------------------ Bedienung
function autosize() { const i = $("#input"); i.style.height = "auto"; i.style.height = Math.min(130, i.scrollHeight) + "px"; updateSend(); }
$("#input").addEventListener("input", autosize);
$("#input").addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#send").click(); } });

$("#send").onclick = () => {
  if (ui.busy || ui.speaking) { ui.abort?.abort(); stopSpeaking(); native.call("pilotStop"); ui.call = false; updateCall(); return; }
  if (ui.listening) { native.call("listenStop"); return; }
  const v = $("#input").value.trim();
  if (v) handle(v); else listen();
};
let pressTimer = 0;
$("#orbWrap").addEventListener("pointerdown", () => { pressTimer = setTimeout(() => { pressTimer = 0; ui.call = !ui.call; updateCall(); toast(ui.call ? L("Gesprächsmodus an – einfach reden.", "Conversation mode on – just talk.") : L("Gesprächsmodus aus.", "Conversation mode off.")); if (ui.call) listen(); }, 650); });
$("#orbWrap").addEventListener("pointerup", () => {
  if (!pressTimer) return; clearTimeout(pressTimer); pressTimer = 0;
  if (ui.busy || ui.speaking) { ui.abort?.abort(); stopSpeaking(); return; }
  listen();
});
$("#camBtn").onclick = () => openCamera("ask");
$("#pilotBtn").onclick = async () => {
  const st = await native.call("pilotStatus");
  if (st.running) { native.call("pilotStop"); return; }
  if (!st.enabled || !st.connected) return openSettings("pilot");
  const goal = $("#input").value.trim();
  if (goal) { $("#input").value = ""; handle("pilot: " + goal); }
  else toast(L("Schreib oder sag, was Pilot tun soll – z. B. „Pilot: öffne die Uhr und stelle einen Wecker auf 7“.", "Write or say what Pilot should do – e.g. “Pilot: open Clock and set an alarm for 7”."), 4500);
};
$("#setBtn").onclick = () => openSettings();
$("#chatsBtn").onclick = () => openChats();

// Zurück-Taste: erst Blätter/Kamera schliessen, dann App in den Hintergrund
globalThis.VisionApp = {
  back() {
    if (!$("#cam").classList.contains("hidden")) { closeCamera(); return true; }
    if (!$("#sheet").classList.contains("hidden")) { $("#sheet").classList.add("hidden"); restartWake(); return true; }
    if (ui.confirmCb) { ui.confirmCb(false); return true; }
    return false;
  },
};

native.on("reminder", d => { toast("⏰ " + d.text, 5000); speak(d.text); });
native.on("open", d => { if (d.text) toast("⏰ " + d.text, 5000); });
native.on("app", d => { if (d.state === "resume") { restartWake(); refreshSource(); } else { wakeOn = false; if (ui.listening && !ui.call) native.call("listenStop"); } });
native.on("gemma", d => { if (d.type === "ready") toast(L("Gemma ist bereit – Vision denkt jetzt auch offline.", "Gemma is ready – Vision now thinks offline too."), 4000); });

// ------------------------------------------------------------------ Start
function applyLang() {
  document.documentElement.lang = lang();
  $("#input").placeholder = t("placeholder");
  setState("idle");
}

async function start() {
  applyLang();
  renderLog();
  updateSend();
  const s = store.settings();
  if (!chat.messages.length) {
    const h = new Date().getHours();
    $("#live").textContent = t(h < 11 ? "greet_m" : h < 18 ? "greet_d" : "greet_e") + (s.name ? ", " + s.name : "") + ".";
  }
  refreshSource();
  if (!s.setupDone) setTimeout(() => openOnboarding(), 500);
  else restartWake();
  // Updates still prüfen (einmal am Tag)
  const last = +localStorage.getItem("v:updCheck") || 0;
  if (isApp && Date.now() - last > 86400000) {
    localStorage.setItem("v:updCheck", Date.now());
    native.call("updateCheck").then(u => { if (u.newer) toast(t("update_new", { v: u.version }) + " " + L("→ Einstellungen", "→ Settings"), 5000); }).catch(() => {});
  }
}
export { applyLang, renderLog, closeCamera };
start();
