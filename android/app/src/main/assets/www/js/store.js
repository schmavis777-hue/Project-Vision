// Alles, was Vision auf dem Handy behält: Einstellungen, Chats, Gedächtnis, Routinen, Gelerntes.
// (KI-Schlüssel und Kopplungsdaten liegen verschlüsselt im Android-Keystore, nicht hier.)

const DEFAULTS = {
  lang: "",              // "" = wie das Handy
  name: "",              // wie Vision dich nennt
  style: "short",        // short | detailed
  rate: 1.0,
  pitch: 0.95,
  voice: "",
  speak: false,          // getippte Antworten auch vorlesen (gesprochene immer)
  wake: false,           // „Vision“ sagen, solange die App offen ist
  order: [],             // Reihenfolge der KI-Anbieter
  gemmaFirst: false,
  paidOk: false,         // Bezahl-KIs (Claude, OpenAI) erst nach Warnung
  city: "",
  linked: null,          // {url, fp, host} – Token im Keystore
  pcFirst: true,
  setupDone: false,
  look: "reactor",
  color: "#4fd8ff",
};

export function createStore(storage = globalThis.localStorage) {
  const mem = {};
  const get = (k, d) => {
    try {
      const raw = storage ? storage.getItem("v:" + k) : mem[k];
      return raw == null ? d : JSON.parse(raw);
    } catch { return d; }
  };
  const set = (k, v) => {
    const raw = JSON.stringify(v);
    if (storage) storage.setItem("v:" + k, raw); else mem[k] = raw;
  };

  const s = {
    settings() { return { ...DEFAULTS, ...get("settings", {}) }; },
    setSettings(patch) { const n = { ...s.settings(), ...patch }; set("settings", n); return n; },

    // ------------------------------------------------------------ Chats
    chats() { return get("chats", []); },
    chat(id) { return s.chats().find(c => c.id === id) || null; },
    currentId() { return get("current", null); },
    setCurrent(id) { set("current", id); },
    newChat(title = "") {
      const c = { id: "c" + Date.now().toString(36) + Math.random().toString(36).slice(2, 5), title, messages: [], updated: Date.now() };
      set("chats", [c, ...s.chats()].slice(0, 60));
      s.setCurrent(c.id);
      return c;
    },
    ensureChat() { return s.chat(s.currentId()) || s.newChat(); },
    addMessage(id, msg) {
      const list = s.chats();
      const c = list.find(x => x.id === id);
      if (!c) return;
      c.messages.push({ ...msg, ts: Date.now() });
      if (c.messages.length > 200) c.messages = c.messages.slice(-200);
      if (!c.title && msg.role === "user") c.title = String(msg.text || "").slice(0, 40);
      c.updated = Date.now();
      list.sort((a, b) => b.updated - a.updated);
      set("chats", list);
    },
    setChatField(id, key, value) { const l = s.chats(); const c = l.find(x => x.id === id); if (c) { c[key] = value; set("chats", l); } },
    renameChat(id, title) { const l = s.chats(); const c = l.find(x => x.id === id); if (c) { c.title = title; set("chats", l); } },
    deleteChat(id) { set("chats", s.chats().filter(c => c.id !== id)); if (s.currentId() === id) set("current", null); },

    // ------------------------------------------------------------ Gedächtnis
    memory() { return get("memory", []); },
    remember(text) {
      const m = s.memory();
      const t = String(text).trim();
      if (!t || m.some(x => x.text.toLowerCase() === t.toLowerCase())) return null;
      const item = { id: Date.now(), text: t, ts: Date.now() };
      set("memory", [item, ...m].slice(0, 300));
      return item;
    },
    recall(query, limit = 8) {
      const words = String(query).toLowerCase().split(/\W+/u).filter(w => w.length > 2);
      const scored = s.memory().map(m => ({ m, n: words.filter(w => m.text.toLowerCase().includes(w)).length }));
      return scored.filter(x => x.n > 0 || !words.length).sort((a, b) => b.n - a.n).slice(0, limit).map(x => x.m);
    },
    forget(query) {
      const q = String(query).toLowerCase();
      const before = s.memory();
      const keep = before.filter(m => !m.text.toLowerCase().includes(q));
      set("memory", keep);
      return before.length - keep.length;
    },

    // ------------------------------------------------------------ Routinen & Gelerntes
    routines() { return get("routines", []); },
    saveRoutines(list) { set("routines", list); },
    lessons() { return get("lessons", []); },
    saveLessons(list) { set("lessons", list); },
  };
  return s;
}

export const store = createStore(globalThis.localStorage || null);
