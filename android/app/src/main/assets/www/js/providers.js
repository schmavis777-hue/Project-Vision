// KI-Anbieter (OpenAI-kompatibel), gleiche Auswahl wie Vision auf dem PC.
// Schlüssel liegen verschlüsselt im Android-Keystore. Fällt einer aus, antwortet der nächste.
import { http, native } from "./native.js";

export const CATALOG = [
  { id: "groq", name: "Groq", free: true, url: "https://api.groq.com/openai/v1",
    fast: "llama-3.1-8b-instant", smart: "openai/gpt-oss-120b", vision: "meta-llama/llama-4-scout-17b-16e-instruct",
    keyPage: "https://console.groq.com/keys", button: "Create API Key", prefix: "gsk_" },
  { id: "gemini", name: "Google Gemini", free: true, url: "https://generativelanguage.googleapis.com/v1beta/openai",
    fast: "gemini-flash-lite-latest", smart: "gemini-flash-latest", vision: "gemini-flash-latest",
    keyPage: "https://aistudio.google.com/apikey", button: "Create API key", prefix: "AIza",
    note: ["Gut mit Fotos. Im Gratis-Plan darf Google deine Anfragen zur Verbesserung nutzen.", "Good with photos. On the free plan Google may use what you send to improve its products."] },
  { id: "nvidia", name: "NVIDIA", free: true, url: "https://integrate.api.nvidia.com/v1",
    fast: "nvidia/nemotron-3.5-lightning-30b-a3b", smart: "nvidia/nemotron-3.5-lightning-30b-a3b", vision: "meta/llama-3.2-11b-vision-instruct",
    keyPage: "https://build.nvidia.com/settings/api-keys", button: "Generate API Key", prefix: "nvapi-" },
  { id: "openrouter", name: "OpenRouter", free: true, url: "https://openrouter.ai/api/v1",
    fast: "meta-llama/llama-3.3-70b-instruct:free", smart: "deepseek/deepseek-chat-v3-0324:free", vision: "qwen/qwen2.5-vl-72b-instruct:free",
    keyPage: "https://openrouter.ai/settings/keys", button: "Create Key", prefix: "sk-or-",
    headers: { "HTTP-Referer": "https://github.com/schmavis777-hue/Project-Vision", "X-Title": "Vision" } },
  { id: "mistral", name: "Mistral", free: true, url: "https://api.mistral.ai/v1",
    fast: "mistral-small-latest", smart: "mistral-large-latest", vision: "pixtral-12b-latest",
    keyPage: "https://console.mistral.ai/api-keys", button: "Create new key" },
  { id: "zai", name: "Z.ai (GLM)", free: true, url: "https://api.z.ai/api/paas/v4",
    fast: "glm-4.5-flash", smart: "glm-4.7-flash", vision: "glm-4.6v-flash",
    keyPage: "https://z.ai/manage-apikey/apikey-list", button: "Create API Key" },
  { id: "sambanova", name: "SambaNova", free: true, url: "https://api.sambanova.ai/v1",
    fast: "Meta-Llama-3.3-70B-Instruct", smart: "DeepSeek-V3.1",
    keyPage: "https://cloud.sambanova.ai/apis", button: "Create API Key" },
  { id: "anthropic", name: "Claude", free: false, url: "https://api.anthropic.com/v1",
    fast: "claude-haiku-5-5", smart: "claude-sonnet-5-5", vision: "claude-sonnet-5-5",
    keyPage: "https://console.anthropic.com/settings/keys", button: "Create Key", prefix: "sk-ant-" },
  { id: "openai", name: "OpenAI", free: false, url: "https://api.openai.com/v1",
    fast: "gpt-4.1-mini", smart: "gpt-4.1", vision: "gpt-4.1-mini",
    keyPage: "https://platform.openai.com/api-keys", button: "Create new secret key", prefix: "sk-" },
];

export const byId = id => CATALOG.find(p => p.id === id);

/** Welche Anbieter haben einen Schlüssel – in der gewünschten Reihenfolge. */
export async function available(settings) {
  const names = new Set(await native.call("keyNames").catch(() => []));
  let list = CATALOG.filter(p => names.has("ai:" + p.id) && (p.free || settings.paidOk));
  const order = settings.order || [];
  list.sort((a, b) => (order.indexOf(a.id) + 1 || 99) - (order.indexOf(b.id) + 1 || 99));
  return list;
}

export const getKey = id => native.call("keyGet", { name: "ai:" + id });

// ------------------------------------------------------------------ Pause bei Fehlern
const cooldown = new Map();
export const resting = id => (cooldown.get(id) || 0) > Date.now();
function rest(id, ms) { cooldown.set(id, Date.now() + ms); }
export function resetCooldowns() { cooldown.clear(); }

export class ProviderError extends Error {
  constructor(msg, { status = 0, retry = true } = {}) { super(msg); this.status = status; this.retry = retry; }
}

/**
 * Eine Anfrage, gestreamt. onToken(text) für jedes Stück. Gibt {content, tool_calls} zurück.
 * Fehler vor dem ersten Wort → ProviderError (der Nächste darf es versuchen).
 */
export async function chat(p, key, { model, messages, tools, onToken, signal, maxTokens = 1200, temperature = 0.5, json = false }) {
  const body = { model, messages, stream: true, max_tokens: maxTokens, temperature };
  if (tools?.length) { body.tools = tools; body.tool_choice = "auto"; }
  if (json) body.response_format = { type: "json_object" };
  let content = "", started = false, errorLine = "";
  const calls = [];
  const onLine = line => {
    if (!line.startsWith("data:")) { errorLine += line; return; }
    const data = line.slice(5).trim();
    if (data === "[DONE]") return;
    let j; try { j = JSON.parse(data); } catch { return; }
    if (j.error) { errorLine = JSON.stringify(j.error); return; }
    const d = j.choices?.[0]?.delta || {};
    if (d.content) {
      started = true;
      content += d.content;
      onToken?.(d.content);
    }
    for (const tc of d.tool_calls || []) {
      const i = tc.index ?? calls.length;
      calls[i] ||= { id: tc.id || "call_" + i, type: "function", function: { name: "", arguments: "" } };
      if (tc.id) calls[i].id = tc.id;
      if (tc.function?.name) calls[i].function.name += tc.function.name;
      if (tc.function?.arguments) calls[i].function.arguments += tc.function.arguments;
      started = true;
    }
  };
  const headers = { "Content-Type": "application/json", Authorization: "Bearer " + key, ...(p.headers || {}) };
  if (p.id === "anthropic") headers["x-api-key"] = key;
  let r;
  try {
    r = await http(p.url + "/chat/completions", { method: "POST", headers, body, stream: true, onLine, signal, timeout: 120000 });
  } catch (e) {
    if (started) return { content, tool_calls: calls.filter(Boolean), partial: true };
    rest(p.id, 20000);
    throw new ProviderError(e.message || "network");
  }
  if (!r.ok) {
    const msg = (r.body || errorLine || "").slice(0, 300);
    if (r.status === 401 || r.status === 403) rest(p.id, 10 * 60000);
    else if (r.status === 429) rest(p.id, 60000);
    else if (r.status >= 500) rest(p.id, 30000);
    throw new ProviderError(`${p.name} ${r.status}: ${msg}`, { status: r.status, retry: r.status !== 400 });
  }
  if (!started && errorLine) { rest(p.id, 30000); throw new ProviderError(`${p.name}: ${errorLine.slice(0, 300)}`); }
  return { content, tool_calls: calls.filter(Boolean) };
}

/** Schlüssel ausprobieren, bevor er gespeichert wird. */
export async function testKey(p, key) {
  const r = await http(p.url + "/chat/completions", {
    method: "POST", timeout: 30000,
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + key, ...(p.id === "anthropic" ? { "x-api-key": key } : {}), ...(p.headers || {}) },
    body: { model: p.fast, messages: [{ role: "user", content: "Say OK" }], max_tokens: 5 },
  });
  if (r.ok) return { ok: true };
  let msg = r.body.slice(0, 200);
  try { const j = JSON.parse(r.body); msg = j.error?.message || j.message || msg; } catch {}
  return { ok: false, status: r.status, msg };
}
