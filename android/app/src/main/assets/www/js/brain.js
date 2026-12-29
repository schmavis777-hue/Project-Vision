// Das Gehirn: gekoppelter PC/Server zuerst (wenn erreichbar), sonst Cloud-KIs der Reihe nach, dann Gemma auf dem Handy.
import { http, native } from "./native.js";
import { store } from "./store.js";
import * as providers from "./providers.js";
import * as tools from "./tools.js";
import { t, lang, fmtDate, fmtTime } from "./i18n.js";

const MAX_STEPS = 6;
let pcRestUntil = 0;

export const stripThink = s => String(s || "").replace(/<think>[\s\S]*?<\/think>/g, "").replace(/^[\s\S]*<\/think>/, "").trim();

export function systemPrompt() {
  const s = store.settings();
  const now = new Date();
  const facts = store.memory().slice(0, 25).map(m => "- " + m.text).join("\n");
  const de = lang() === "de";
  return [
    de ? "Du bist Vision, ein persönlicher KI-Assistent – wie J.A.R.V.I.S. – und läufst als App auf dem Android-Handy des Nutzers."
       : "You are Vision, a personal AI assistant – like J.A.R.V.I.S. – running as an app on the user's Android phone.",
    s.name ? (de ? `Der Nutzer heisst ${s.name}.` : `The user's name is ${s.name}.`) : "",
    de ? `Jetzt: ${fmtDate(now)}, ${fmtTime(now)}.` : `Now: ${fmtDate(now)}, ${fmtTime(now)}.`,
    s.city ? (de ? `Wohnort/Standard-Ort: ${s.city}.` : `Home town / default place: ${s.city}.`) : "",
    de ? "Antworte auf Deutsch (Schweizer Schreibweise: ss statt ß)." : "Answer in English.",
    s.style === "detailed"
      ? (de ? "Antworte gründlich, aber klar gegliedert." : "Answer thoroughly but clearly structured.")
      : (de ? "Antworte kurz und natürlich – Antworten werden oft vorgelesen: keine Tabellen, kaum Markdown, Zahlen ausschreiben, wo es hilft."
            : "Answer briefly and naturally – answers are often read aloud: no tables, little markdown."),
    de ? "Nutze Werkzeuge für Aktuelles (Suche, Wetter, News), für Handy-Aktionen und use_phone (Pilot) für Dinge in anderen Apps. Erfinde nichts; bei aktuellen Fragen zuerst suchen und die Quelle kurz nennen. Wenn der Nutzer etwas Dauerhaftes über sich erzählt, merk es dir mit remember."
       : "Use tools for current information (search, weather, news), phone actions, and use_phone (Pilot) for things in other apps. Don't make things up; for current questions search first and briefly name the source. When the user shares something lasting about themselves, store it with remember.",
    facts ? (de ? "Was du über den Nutzer weisst:\n" : "What you know about the user:\n") + facts : "",
  ].filter(Boolean).join("\n");
}

function historyMessages(chat, limit = 16) {
  let msgs = (chat?.messages || []).filter(m => m.role === "user" || m.role === "assistant");
  if (msgs.length && msgs[msgs.length - 1].role === "user") msgs = msgs.slice(0, -1);   // die aktuelle Frage kommt extra
  return msgs.slice(-limit)
    .map(m => ({ role: m.role, content: String(m.text || "") }));
}

function userContent(text, images) {
  if (!images?.length) return text;
  return [{ type: "text", text: text || (lang() === "de" ? "Was siehst du?" : "What do you see?") },
    ...images.map(url => ({ type: "image_url", image_url: { url } }))];
}

// ------------------------------------------------------------------ gekoppelter PC / Server
export async function pcLink() {
  const s = store.settings();
  if (!s.linked?.url) return null;
  const token = await native.call("keyGet", { name: "pc:token" });
  return token ? { ...s.linked, token } : null;
}

export async function pcPing(link) {
  try {
    const r = await http(link.url + "/api/status", { headers: { "x-vision-token": link.token }, pin: link.fp, timeout: 6000, connectTimeout: 4000 });
    return r.ok ? r.json() : null;
  } catch { return null; }
}

async function pcChat(link, { text, images, chat, channel, onToken, onTool, signal }) {
  let full = "", error = "", conv = chat?.pcConv || null, awaiting = false;
  const r = await http(link.url + "/api/chat", {
    method: "POST", stream: true, pin: link.fp, timeout: 180000, signal,
    headers: { "Content-Type": "application/json", "x-vision-token": link.token },
    body: { message: text || "", conversation_id: conv, images: images || [], channel: channel === "voice" ? "voice" : "chat" },
    onLine(line) {
      if (!line.startsWith("data:")) return;
      let ev; try { ev = JSON.parse(line.slice(5)); } catch { return; }
      if (ev.type === "conv") conv = ev.id;
      else if (ev.type === "token") { full += ev.text; onToken?.(ev.text); }
      else if (ev.type === "tool_start") onTool?.(ev.label);
      else if (ev.type === "approval") awaiting = true;
      else if (ev.type === "error") error = ev.text;
    },
  });
  if (r.status === 401 || r.status === 403) throw Object.assign(new Error("pc-auth"), { auth: true });
  if (!r.ok) throw new Error("pc " + r.status);
  if (error && !full) throw new Error(error);
  return { text: full, conv, awaiting };
}

// ------------------------------------------------------------------ Gemma (auf dem Handy)
export async function gemmaReady() {
  try { return !!(await native.call("gemmaStatus")).ready; } catch { return false; }
}

async function gemmaChat({ text, images, chat, onToken }) {
  const turns = historyMessages(chat, 8).map(m => ({ role: m.role, text: m.content }));
  const image = images?.[0]?.split(",")[1] || "";
  let full = "";
  const rid = await new Promise((resolve, reject) => {
    // ID wird von native.call vergeben; wir hören auf alle Gemma-Stücke während dieser Anfrage
    const off = native.on("gemma", d => { if (d.type === "data") { full += d.text; onToken?.(d.text); } });
    native.call("gemma", { system: systemPrompt(), turns, ask: text || "?", image })
      .then(() => { off(); resolve(true); }, e => { off(); reject(e); });
  });
  return rid ? stripThink(full) : "";
}

// ------------------------------------------------------------------ Hauptfunktion
/**
 * Denkt über eine Nachricht nach. Gibt {text, source} zurück.
 * hooks: onToken, onTool(label), onSource(name), confirm(text, opts), pilot(goal), signal
 */
export async function think({ text, images = [], chat = null, channel = "chat", forcePc = false, hooks = {} }) {
  const s = store.settings();
  const { onToken, onTool, onSource, signal } = hooks;

  // 1) PC / Server
  const link = await pcLink();
  if (link && (forcePc || (s.pcFirst && Date.now() > pcRestUntil))) {
    try {
      onSource?.("pc");
      const r = await pcChat(link, { text, images, chat, channel, onToken, onTool, signal });
      if (chat && r.conv) chat.pcConv = r.conv;
      return { text: r.text, source: "pc", conv: r.conv, awaiting: r.awaiting };
    } catch (e) {
      if (signal?.aborted) return { text: "", source: "pc" };
      pcRestUntil = Date.now() + 60000;
      if (forcePc) return { text: e.auth ? "PC: Kopplung abgelaufen – bitte neu koppeln." : t("pc_down"), source: "error" };
      onSource?.("pc-down");
    }
  } else if (forcePc) {
    return { text: t("pc_down"), source: "error" };
  }

  // 2) Cloud-KIs
  let list = (await providers.available(s)).filter(p => !providers.resting(p.id));
  if (images.length) list = list.filter(p => p.vision);
  const gemma = await gemmaReady();
  const messages = [{ role: "system", content: systemPrompt() }, ...historyMessages(chat), { role: "user", content: userContent(text, images) }];
  const toolDefs = tools.schemas({ pilot: !!hooks.pilot });
  const order = s.gemmaFirst && gemma ? ["gemma", ...list] : [...list, ...(gemma ? ["gemma"] : [])];
  let lastErr = null;

  for (const p of order) {
    if (signal?.aborted) break;
    if (p === "gemma") {
      try {
        onSource?.("gemma");
        return { text: await gemmaChat({ text, images, chat, onToken }), source: "gemma" };
      } catch (e) { lastErr = e; continue; }
    }
    const key = await providers.getKey(p.id);
    if (!key) continue;
    onSource?.(p.name);
    const model = images.length ? p.vision : p.smart;
    try {
      for (let step = 0; step < MAX_STEPS; step++) {
        const last = step === MAX_STEPS - 1;
        const r = await providers.chat(p, key, { model, messages, tools: last ? undefined : toolDefs, onToken, signal });
        if (!r.tool_calls?.length) return { text: stripThink(r.content), source: p.name };
        messages.push({ role: "assistant", content: r.content || "", tool_calls: r.tool_calls });
        for (const c of r.tool_calls) {
          let args = {};
          try { args = JSON.parse(c.function.arguments || "{}"); } catch {}
          onTool?.(tools.label(c.function.name));
          let out;
          try { out = await tools.run(c.function.name, args, hooks); } catch (e) { out = "Fehler: " + (e.message || e); }
          messages.push({ role: "tool", tool_call_id: c.id, name: c.function.name, content: String(out).slice(0, 8000) });
        }
      }
    } catch (e) {
      lastErr = e;
      if (e instanceof providers.ProviderError && e.retry !== false) continue;
      if (e instanceof providers.ProviderError) continue;
      throw e;
    }
  }
  if (!list.length && !gemma) return { text: t("no_ai"), source: "none" };
  return { text: t("all_busy") + (lastErr ? "\n(" + String(lastErr.message).slice(0, 160) + ")" : ""), source: "error" };
}

/** Kurze Hilfsanfrage ohne Werkzeuge und ohne Verlauf (Pilot, Zusammenfassungen). JSON optional. */
export async function ask(prompt, { system = "", json = false, signal } = {}) {
  const s = store.settings();
  const list = (await providers.available(s)).filter(p => !providers.resting(p.id));
  for (const p of list) {
    const key = await providers.getKey(p.id);
    if (!key) continue;
    try {
      const r = await providers.chat(p, key, {
        model: p.smart, json, signal, maxTokens: 700, temperature: 0.2,
        messages: [...(system ? [{ role: "system", content: system }] : []), { role: "user", content: prompt }],
      });
      return stripThink(r.content);
    } catch (e) { if (!(e instanceof providers.ProviderError)) throw e; }
  }
  if (await gemmaReady()) {
    let out = "";
    const off = native.on("gemma", d => { if (d.type === "data") out += d.text; });
    try { await native.call("gemma", { system, turns: [], ask: prompt, image: "" }); } finally { off(); }
    return stripThink(out);
  }
  throw new Error("no-ai");
}
