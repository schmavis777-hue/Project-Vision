// Verbindung zur Android-App (VisionNative). Im normalen Browser: Ersatz zum Testen der Oberfläche.
const g = globalThis;
const pending = new Map();
const listeners = {};
let seq = 0;

g.__vn = {
  done(id, ok, data) {
    const p = pending.get(id);
    if (!p) return;
    pending.delete(id);
    ok ? p.res(data) : p.rej(new Error(String(data)));
  },
  event(name, data) {
    for (const f of listeners[name] || []) {
      try { f(data); } catch (e) { console.error(e); }
    }
  },
};

export const isApp = !!(g.VisionNative && g.VisionNative.call);

const real = {
  call(method, args = {}) {
    return new Promise((res, rej) => {
      const id = "c" + (++seq);
      pending.set(id, { res, rej });
      g.VisionNative.call(id, method, JSON.stringify(args));
    });
  },
};

/** Ersatz im Browser (Vorschau der Oberfläche, Tests überschreiben ihn mit setNative). */
const mock = {
  async call(method, args = {}) {
    switch (method) {
      case "info": return { version: "dev", sdk: 0, brand: "Browser", model: "", ramGb: 8, lang: navigator.language || "de" };
      case "keyGet": return g.localStorage?.getItem("key:" + args.name) ?? null;
      case "keySet": g.localStorage?.setItem("key:" + args.name, args.value); return true;
      case "keyDel": g.localStorage?.removeItem("key:" + args.name); return true;
      case "keyNames": return Object.keys(g.localStorage || {}).filter(k => k.startsWith("key:")).map(k => k.slice(4));
      case "http": {
        const r = await fetch(args.url, { method: args.method || "GET", headers: args.headers || {}, body: args.body ?? undefined });
        if (args.stream && r.body) {
          const rd = r.body.getReader(); const dec = new TextDecoder(); let buf = "";
          for (;;) {
            const { value, done } = await rd.read(); if (done) break;
            buf += dec.decode(value, { stream: true });
            let i; while ((i = buf.indexOf("\n")) >= 0) { const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1); if (line) g.__vn.event("http", { rid: args.rid, line }); }
          }
          if (buf.trim()) g.__vn.event("http", { rid: args.rid, line: buf.trim() });
          return { status: r.status, body: "" };
        }
        return { status: r.status, body: await r.text() };
      }
      case "battery": return { percent: 81, charging: false };
      case "pilotStatus": return { supported: true, enabled: false, connected: false, running: false };
      case "gemmaStatus": return { ready: false, size: 2481831936 };
      case "noticeAccess": return { enabled: false };
      case "notices": return { enabled: false, items: [] };
      case "reminders": case "voices": case "apps": return [];
      case "info": return { version: "dev", sdk: 0, brand: "Browser", model: "", ramGb: 8, lang: "de" };
      case "sttAvailable": return false;
      case "updateCheck": return { newer: false, current: "dev" };
      case "speak": setTimeout(() => g.__vn.event("tts", { type: "done", uid: args.uid }), 400); return true;
      default: return true;
    }
  },
};

let impl = isApp ? real : mock;

export const native = {
  call: (m, a) => impl.call(m, a),
  on(name, fn) {
    (listeners[name] ||= []).push(fn);
    return () => { listeners[name] = (listeners[name] || []).filter(f => f !== fn); };
  },
  emit(name, data) { g.__vn.event(name, data); },
};

/** Für Tests: eigene Umsetzung einsetzen. */
export function setNative(fake) { impl = fake; }

/** HTTP über Android (ohne CORS-Grenzen), optional als Zeilen-Stream und mit Zertifikat-Pinning. */
export async function http(url, { method = "GET", headers = {}, body = null, stream = false, onLine, pin, timeout, signal } = {}) {
  const rid = "h" + (++seq);
  let off = null;
  if (stream) off = native.on("http", d => { if (d.rid === rid) onLine?.(d.line); });
  const abort = () => native.call("httpAbort", { rid }).catch(() => {});
  signal?.addEventListener?.("abort", abort);
  try {
    const r = await native.call("http", {
      rid, url, method, headers, stream, pin: pin || "", timeout: timeout || 90000,
      body: body == null ? null : (typeof body === "string" ? body : JSON.stringify(body)),
    });
    return { status: r.status, ok: r.status < 400, body: r.body || "", json() { return JSON.parse(this.body || "null"); } };
  } finally {
    off?.();
    signal?.removeEventListener?.("abort", abort);
  }
}
