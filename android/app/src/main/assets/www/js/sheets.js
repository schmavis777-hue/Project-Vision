// Einstellungen, Einrichtung, Chats, KI-Schlüssel, PC koppeln.
import { native, http } from "./native.js";
import { store } from "./store.js";
import { t, L, lang } from "./i18n.js";
import * as providers from "./providers.js";
import * as brain from "./brain.js";
import { toast, openCamera, switchChat, newChat, applyLang, renderLog, restartWake, speak } from "./app.js";

const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const sw = (id, on) => `<label class="sw"><input type="checkbox" id="${id}" ${on ? "checked" : ""}><i></i></label>`;

function sheet(html, after) {
  $("#sheetBody").innerHTML = html;
  $("#sheet").classList.remove("hidden");
  $("#sheet").onclick = e => { if (e.target.id === "sheet") close(); };
  $("#sheetBody").querySelectorAll("[data-close]").forEach(b => b.onclick = close);
  after?.();
}
function close() { $("#sheet").classList.add("hidden"); restartWake(); }

// ------------------------------------------------------------------ Quelle oben anzeigen
export async function refreshSource(name) {
  const el = $("#source");
  if (name && name !== "pc-down") { el.innerHTML = `<b>●</b> ${esc(name === "pc" ? (store.settings().linked?.host || "PC") : name)}`; return; }
  const link = await brain.pcLink();
  if (link) {
    const ok = await brain.pcPing(link);
    if (ok) { el.innerHTML = `<b>●</b> ${esc(link.host || "PC")}`; return; }
  }
  const list = await providers.available(store.settings());
  if (list.length) el.innerHTML = `<b>●</b> ${esc(list[0].name)}`;
  else if (await brain.gemmaReady()) el.innerHTML = `<b>●</b> GEMMA`;
  else el.innerHTML = `<span style="color:var(--amber)">○</span> ${esc(t("offline"))}`;
}

// ------------------------------------------------------------------ Einrichtung: „Wie soll Vision denken?“
export function openOnboarding() {
  const s = store.settings();
  sheet(`
    <h2>${L("Willkommen bei Vision", "Welcome to Vision")}</h2>
    <label class="label">${L("Sprache", "Language")}</label>
    <select class="field" id="obLang"><option value="">${L("Wie das Handy", "Like the phone")}</option><option value="de">Deutsch</option><option value="en">English</option></select>
    <label class="label">${L("Wie soll ich dich nennen?", "What should I call you?")}</label>
    <input class="field" id="obName" value="${esc(s.name)}" placeholder="${L("Dein Name", "Your name")}">
    <h3>${L("Wie soll Vision denken?", "How should Vision think?")}</h3>
    <button class="card" id="obKey"><b>${L("KI-Schlüssel (gratis)", "AI key (free)")}</b><small>${L("Für die meisten am besten. Groq, Google, NVIDIA oder OpenRouter – in 2 Minuten.", "Best for most people. Groq, Google, NVIDIA or OpenRouter – in 2 minutes.")}</small></button>
    <button class="card" id="obGemma"><b>${L("Auf diesem Handy", "On this phone")}</b><small>${L("Privat und offline mit Gemma. 2,5 GB im WLAN, am besten ab 6 GB Arbeitsspeicher.", "Private and offline with Gemma. 2.5 GB on Wi-Fi, best with 6 GB of memory or more.")}</small></button>
    <button class="card" id="obPc"><b>${L("Mit meinem PC oder Server koppeln", "Link my PC or server")}</b><small>${L("Nutzt Vision auf deinem PC/Laptop-Server: gleiche KI, Werkzeuge und Aufträge.", "Uses Vision on your PC/laptop server: same AI, tools and jobs.")}</small></button>
    <p class="note">${L("Du kannst später alles unter Einstellungen ergänzen. Am besten zwei Wege einrichten – dann springt einer ein, wenn der andere nicht kann.", "You can add the others later in Settings. Set up two if you can – one takes over when the other can't.")}</p>
    <button class="btn" id="obLater" style="width:100%">${L("Später", "Later")}</button>`, () => {
    $("#obLang").value = s.lang;
    const save = () => { store.setSettings({ lang: $("#obLang").value, name: $("#obName").value.trim(), setupDone: true }); applyLang(); renderLog(); };
    $("#obLang").onchange = () => { save(); openOnboarding(); };
    $("#obKey").onclick = () => { save(); openKeys(); };
    $("#obGemma").onclick = () => { save(); openGemma(); };
    $("#obPc").onclick = () => { save(); openLink(); };
    $("#obLater").onclick = () => { save(); close(); };
  });
}

// ------------------------------------------------------------------ KI-Schlüssel
export async function openKeys() {
  const names = new Set(await native.call("keyNames"));
  const s = store.settings();
  const card = p => `<button class="card ${names.has("ai:" + p.id) ? "ok" : ""}" data-p="${p.id}"><b>${esc(p.name)}${p.free ? "" : " · " + L("kostet", "paid")}</b><small>${p.free ? L("Gratis", "Free") : L("Bezahlt – nur nach Kostenwarnung", "Paid – only after a cost warning")}${p.note ? " · " + esc(p.note[lang() === "de" ? 0 : 1]) : ""}</small></button>`;
  sheet(`<h2>${L("KI und Schlüssel", "AI and keys")}</h2>
    <p class="note">${L("Tippe auf einen Dienst. Mehrere Schlüssel = Vision wechselt, wenn einer besetzt ist.", "Tap a service. Several keys = Vision switches when one is busy.")}</p>
    ${providers.CATALOG.filter(p => p.free).map(card).join("")}
    <h3>${L("Bezahlt", "Paid")}</h3>
    <div class="row2"><span>${L("Bezahl-KIs erlauben (Claude, OpenAI)", "Allow paid AIs (Claude, OpenAI)")}<small>${L("Kostet pro Anfrage. Nur einschalten, wenn du das willst.", "Costs per request. Only switch on if you want that.")}</small></span>${sw("paidOk", s.paidOk)}</div>
    ${providers.CATALOG.filter(p => !p.free).map(card).join("")}
    <h3>${L("Reihenfolge", "Order")}</h3>
    <input class="field mono" id="order" value="${esc((s.order || []).join(","))}" placeholder="groq,gemini,nvidia">
    <p class="note">${L("Komma-getrennt. Wer zuerst steht, antwortet zuerst. Danach kommt Gemma auf dem Handy.", "Comma-separated. First one answers first. Gemma on the phone comes after.")}</p>
    <button class="btn" data-close style="width:100%">${t("close")}</button>`, () => {
    $("#sheetBody").querySelectorAll("[data-p]").forEach(b => b.onclick = () => openKey(b.dataset.p));
    $("#paidOk").onchange = async e => {
      if (e.target.checked && !await window.confirm(L("Bezahl-KIs kosten bei jeder Anfrage Geld (meist Rappen, bei Bildern mehr). Trotzdem einschalten?", "Paid AIs cost money with every request (usually cents, more for images). Switch on anyway?"))) { e.target.checked = false; return; }
      store.setSettings({ paidOk: e.target.checked });
    };
    $("#order").onchange = e => store.setSettings({ order: e.target.value.split(",").map(x => x.trim().toLowerCase()).filter(Boolean) });
  });
}

async function openKey(id) {
  const p = providers.byId(id);
  const has = !!(await native.call("keyGet", { name: "ai:" + id }));
  sheet(`<h2>${esc(p.name)}</h2>
    <ol class="steps">
      <li>${L("Tippe auf <b>Öffnen</b> und melde dich an.", "Tap <b>Open</b> and sign in.")}</li>
      <li>${L(`Tippe dort auf <b>${esc(p.button)}</b>, gib einen beliebigen Namen ein und kopiere den Schlüssel.`, `Tap <b>${esc(p.button)}</b> there, give it any name and copy the key.`)}</li>
      <li>${L("Komm zurück und tippe auf <b>Schlüssel einfügen</b>. Vision probiert ihn aus, bevor er gespeichert wird.", "Come back and tap <b>Paste my key</b>. Vision tries it before saving.")}</li>
    </ol>
    <button class="btn" id="kOpen" style="width:100%;margin-bottom:10px">${L("Öffnen", "Open")}</button>
    <button class="btn primary" id="kPaste" style="width:100%;margin-bottom:10px">${L("Schlüssel einfügen", "Paste my key")}</button>
    <input class="field mono" id="kIn" placeholder="${esc(p.prefix || "")}…" autocomplete="off" spellcheck="false">
    <p class="note" id="kMsg">${has ? L("Ein Schlüssel ist gespeichert.", "A key is saved.") : ""}</p>
    <p class="warn">${L("Zeig Schlüssel nie in Videos oder Screenshots – wer ihn sieht, kann ihn benutzen.", "Never show keys in videos or screenshots – anyone who sees one can use it.")}</p>
    <div style="display:flex;gap:10px">${has ? `<button class="btn danger" id="kDel">${L("Löschen", "Delete")}</button>` : ""}<button class="btn" id="kBack">${L("Zurück", "Back")}</button></div>`, () => {
    $("#kOpen").onclick = () => native.call("openUrl", { url: p.keyPage });
    $("#kBack").onclick = () => openKeys();
    $("#kDel") && ($("#kDel").onclick = async () => { await native.call("keyDel", { name: "ai:" + id }); toast(L("Gelöscht.", "Deleted.")); openKeys(); refreshSource(); });
    const tryKey = async key => {
      key = String(key || "").trim().replace(/^["']|["']$/g, "");
      if (key.length < 12) { $("#kMsg").textContent = L("Das sieht nicht wie ein Schlüssel aus.", "That doesn't look like a key."); return; }
      $("#kMsg").textContent = L("Probiere den Schlüssel aus …", "Trying the key …");
      try {
        const r = await providers.testKey(p, key);
        if (r.ok || r.status === 429) {
          await native.call("keySet", { name: "ai:" + id, value: key });
          providers.resetCooldowns();
          const s = store.settings();
          if (!(s.order || []).includes(id)) store.setSettings({ order: [...(s.order || []), id], setupDone: true });
          toast(L(`${p.name} ist bereit.`, `${p.name} is ready.`));
          refreshSource(); openKeys();
        } else $("#kMsg").textContent = L("Nicht angenommen: ", "Not accepted: ") + (r.msg || r.status);
      } catch (e) { $("#kMsg").textContent = L("Keine Verbindung: ", "No connection: ") + e.message; }
    };
    $("#kPaste").onclick = async () => tryKey($("#kIn").value || await native.call("clipboard", {}));
    $("#kIn").onchange = e => tryKey(e.target.value);
  });
}

// ------------------------------------------------------------------ Gemma
async function openGemma() {
  const info = await native.call("info");
  const draw = async () => {
    const g = await native.call("gemmaStatus");
    const s = store.settings();
    sheet(`<h2>Gemma ${L("auf dem Handy", "on the phone")}</h2>
      <p class="note">${L("Googles Gemma 4 E2B läuft direkt auf deinem Handy: privat, ohne Internet, sieht auch Fotos. Langsamer als eine Cloud-KI und braucht mehr Akku.", "Google's Gemma 4 E2B runs right on your phone: private, offline, sees photos too. Slower than a cloud AI and uses more battery.")}</p>
      ${info.ramGb && info.ramGb < 5.5 ? `<p class="warn">${L(`Dein Handy hat ${info.ramGb} GB Arbeitsspeicher – Gemma kann langsam sein oder sich schliessen.`, `Your phone has ${info.ramGb} GB of memory – Gemma may be slow or close.`)}</p>` : ""}
      ${g.ready ? `<p>✓ ${L("Gemma ist bereit.", "Gemma is ready.")}</p>
          <div class="row2"><span>${L("Immer zuerst Gemma", "Always use Gemma first")}<small>${L("Sonst nur, wenn keine Cloud-KI antwortet.", "Otherwise only when no cloud AI answers.")}</small></span>${sw("gFirst", s.gemmaFirst)}</div>
          <button class="btn danger" id="gDel" style="width:100%;margin-top:10px">${L("Gemma löschen (2,5 GB frei)", "Delete Gemma (frees 2.5 GB)")}</button>`
        : g.downloading ? `<p>${L("Lädt …", "Downloading …")} ${Math.round((g.progress || 0) * 100)} %${g.paused ? " – " + L("wartet auf WLAN", "waiting for Wi-Fi") : ""}</p><div class="bar"><i style="width:${Math.round((g.progress || 0) * 100)}%"></i></div>
          <p class="note">${L("Du kannst Vision verlassen, der Download läuft weiter. Bleibt er bei 0 %: Stelle dein WLAN in Androids Einstellungen auf „Ohne Volumenbegrenzung“.", "You can leave Vision, it keeps downloading. Stuck at 0 %? Set your Wi-Fi to “Unmetered” in Android's settings.")}</p>
          <button class="btn danger" id="gCancel" style="width:100%">${t("cancel")}</button>`
        : g.checking ? `<p>${L("Prüfe die Datei …", "Checking the file …")}</p>`
        : `<button class="btn primary" id="gGet" style="width:100%">${L("Herunterladen (2,5 GB, im WLAN)", "Download (2.5 GB, on Wi-Fi)")}</button>${g.failed ? `<p class="warn">${L("Der letzte Download ist fehlgeschlagen.", "The last download failed.")}</p>` : ""}`}
      <button class="btn" data-close style="width:100%;margin-top:12px">${t("close")}</button>`, () => {
      $("#gGet") && ($("#gGet").onclick = async () => {
        const r = await native.call("gemmaGet");
        if (!r.ok) toast(r.msg === "space" ? L("Gemma braucht 3 GB freien Speicher.", "Gemma needs 3 GB of free space.") : L("Download nicht möglich.", "Download not possible."));
        draw();
      });
      $("#gCancel") && ($("#gCancel").onclick = async () => { await native.call("gemmaCancel"); draw(); });
      $("#gDel") && ($("#gDel").onclick = async () => { await native.call("gemmaDelete"); draw(); refreshSource(); });
      $("#gFirst") && ($("#gFirst").onchange = e => store.setSettings({ gemmaFirst: e.target.checked }));
      if (g.downloading || g.checking) setTimeout(() => { if (!$("#sheet").classList.contains("hidden") && $("#gCancel, #sheetBody .bar")) draw(); }, 2500);
    });
  };
  draw();
}

// ------------------------------------------------------------------ PC / Server koppeln
function parseCode(code) {
  let raw = String(code).trim().replace(/^VISION-/, "").replace(/-/g, "+").replace(/_/g, "/");
  raw += "=".repeat((4 - raw.length % 4) % 4);
  const d = JSON.parse(atob(raw));
  if (!d.u || !d.t || !d.f) throw new Error("code");
  return d;
}

export async function linkWithCode(code) {
  let d;
  try { d = parseCode(code); } catch { toast(L("Ungültiger Code.", "Invalid code.")); return; }
  const host = d.h || d.u.replace(/^https?:\/\//, "");
  const ok = await new Promise(res => {
    sheet(`<h2>${L("Mit PC koppeln?", "Link to PC?")}</h2><p>${L(`Vision auf <b>${esc(host)}</b> wird dein Gehirn, wenn es erreichbar ist. Freie KI-Schlüssel des PCs werden aufs Handy kopiert, damit Vision auch ohne PC weiterdenkt.`, `Vision on <b>${esc(host)}</b> becomes your brain when it's reachable. The PC's free AI keys are copied to the phone so Vision keeps thinking without the PC.`)}</p>
      <div style="display:flex;gap:10px"><button class="btn" id="lNo">${t("no")}</button><button class="btn primary" id="lYes">${t("yes")}</button></div>`, () => {
      $("#lNo").onclick = () => { close(); res(false); };
      $("#lYes").onclick = () => res(true);
    });
  });
  if (!ok) return;
  $("#sheetBody").innerHTML = `<h2>${L("Verbinde …", "Connecting …")}</h2>`;
  const link = { url: d.u.replace(/\/$/, ""), fp: d.f, host, token: d.t };
  const st = await brain.pcPing(link);
  if (!st) {
    sheet(`<h2>${L("Keine Verbindung", "No connection")}</h2><p>${L("Der PC antwortet nicht. Prüfe: Vision läuft auf dem PC, Handy im selben WLAN (oder beide in Tailscale), Handy-Zugang am PC eingeschaltet.", "The PC isn't answering. Check: Vision runs on the PC, the phone is on the same Wi-Fi (or both in Tailscale), phone access is on at the PC.")}</p>
      <button class="btn" data-close style="width:100%">${t("close")}</button>`);
    return;
  }
  await native.call("keySet", { name: "pc:token", value: d.t });
  store.setSettings({ linked: { url: link.url, fp: link.fp, host }, setupDone: true });
  // Freie KI-Schlüssel des PCs übernehmen (Mail-, Telegram- und Telefon-Geheimnisse nie)
  let copied = 0;
  try {
    const r = await http(link.url + "/api/phone/keys", { headers: { "x-vision-token": d.t }, pin: link.fp, timeout: 8000 });
    if (r.ok) {
      const keys = r.json().keys || {};
      for (const [id, key] of Object.entries(keys)) {
        const p = providers.byId(id);
        if (!p || !key || (!p.free && !store.settings().paidOk)) continue;
        await native.call("keySet", { name: "ai:" + id, value: key }); copied++;
        const s = store.settings(); if (!(s.order || []).includes(id)) store.setSettings({ order: [...(s.order || []), id] });
      }
    }
  } catch {}
  providers.resetCooldowns();
  sheet(`<h2>✓ ${L("Gekoppelt", "Linked")}</h2><p>${L(`Verbunden mit <b>${esc(host)}</b>.`, `Connected to <b>${esc(host)}</b>.`)}${copied ? " " + L(`${copied} KI-Schlüssel übernommen.`, `${copied} AI keys copied.`) : ""}</p>
    <p class="note">${L("Handy-Befehle (Wecker, Taschenlampe …) bleiben auf dem Handy. Sag „… auf dem PC“, um etwas am PC zu tun.", "Phone commands (alarm, flashlight …) stay on the phone. Say “… on my PC” to do something on the PC.")}</p>
    <button class="btn primary" data-close style="width:100%">OK</button>`);
  refreshSource();
}

async function openLink() {
  const s = store.settings();
  const link = await brain.pcLink();
  const st = link ? await brain.pcPing(link) : null;
  sheet(`<h2>${L("Dein PC / Server", "Your PC / server")}</h2>
    ${link ? `<p>${st ? "✓ " + L("Verbunden mit", "Connected to") : "○ " + L("Gekoppelt, aber gerade nicht erreichbar:", "Linked, but not reachable right now:")} <b>${esc(link.host)}</b></p>
      <div class="row2"><span>${L("PC zuerst fragen", "Ask the PC first")}<small>${L("Wenn erreichbar, denkt Vision auf dem PC (gleicher Chat, gleiche Werkzeuge).", "When reachable, Vision thinks on the PC (same chat, same tools).")}</small></span>${sw("pcFirst", s.pcFirst)}</div>
      <button class="btn danger" id="unlink" style="width:100%;margin-top:10px">${L("Diesen PC und seine KI-Schlüssel vergessen", "Forget this PC and its AI keys")}</button>`
    : `<ol class="steps">
      <li>${L("Am PC: Vision starten, im HUD oben rechts das Handy-Symbol (oder <b>vision phone</b>).", "On the PC: start Vision, open the phone page in the HUD (or <b>vision phone</b>).")}</li>
      <li>${L("Unterwegs: <a href=\"https://tailscale.com/download\">Tailscale</a> auf PC und Handy mit demselben Konto – nur deine Geräte kommen dran.", "On the go: <a href=\"https://tailscale.com/download\">Tailscale</a> on PC and phone with the same account – only your devices can reach it.")}</li>
      <li>${L("Hier auf <b>QR-Code scannen</b> tippen und den <b>App-Code</b> scannen.", "Tap <b>Scan the QR code</b> here and scan the <b>app code</b>.")}</li></ol>
      <button class="btn primary" id="scan" style="width:100%;margin-bottom:10px">${L("QR-Code scannen", "Scan the QR code")}</button>
      <input class="field mono" id="codeIn" placeholder="VISION-…">
      <button class="btn" id="codeGo" style="width:100%">${L("Code verwenden", "Use code")}</button>`}
    <button class="btn" data-close style="width:100%;margin-top:12px">${t("close")}</button>`, () => {
    $("#scan") && ($("#scan").onclick = () => { close(); openCamera("qr"); });
    $("#codeGo") && ($("#codeGo").onclick = () => linkWithCode($("#codeIn").value));
    $("#pcFirst") && ($("#pcFirst").onchange = e => store.setSettings({ pcFirst: e.target.checked }));
    $("#unlink") && ($("#unlink").onclick = async () => {
      if (!window.confirm(L("PC vergessen? Die vom PC kopierten KI-Schlüssel werden auch gelöscht.", "Forget the PC? The AI keys copied from it are deleted too."))) return;
      await native.call("keyDel", { name: "pc:token" });
      for (const n of await native.call("keyNames")) if (n.startsWith("ai:")) await native.call("keyDel", { name: n });
      store.setSettings({ linked: null, order: [] });
      toast(L("PC vergessen.", "PC forgotten.")); refreshSource(); openLink();
    });
  });
}

// ------------------------------------------------------------------ Pilot einrichten
async function openPilot() {
  const st = await native.call("pilotStatus");
  const info = await native.call("info");
  sheet(`<h2>Pilot</h2>
    <p class="note">${L("Pilot tippt, schreibt und scrollt in anderen Apps für dich. Er fragt, bevor er sendet, kauft, löscht oder installiert, tippt nie Passwörter und bleibt aus Bank- und Bezahl-Apps draussen. STOPP oben beendet ihn sofort; nach 5 ruhigen Minuten und beim Sperren schaltet er sich aus.", "Pilot taps, types and scrolls in other apps for you. It asks before it sends, buys, deletes or installs, never types passwords and stays out of banking and payment apps. STOP at the top ends it at once; it switches off after 5 quiet minutes and when the phone locks.")}</p>
    <p>${st.enabled && st.connected ? "✓ " + L("Pilot ist eingeschaltet.", "Pilot is on.") : "○ " + L("Pilot ist aus.", "Pilot is off.")}</p>
    ${st.enabled && st.connected ? "" : `
    <h3>1 · ${L("Schalter", "Switch")}</h3>
    <ol class="steps"><li>${L("Tippe auf <b>Bedienungshilfen öffnen</b>.", "Tap <b>Open accessibility</b>.")}</li>
      <li>${L("<b>Installierte Apps</b> bzw. <b>Heruntergeladene Apps</b> → <b>Vision Pilot</b>.", "<b>Installed apps</b> or <b>Downloaded apps</b> → <b>Vision Pilot</b>.")}</li>
      <li>${L("Schalter an, <b>Zulassen</b>.", "Switch on, <b>Allow</b>.")}</li></ol>
    <button class="btn primary" id="pOpen" style="width:100%">${L("Bedienungshilfen öffnen", "Open accessibility")}</button>
    <h3>2 · ${L("Falls „Eingeschränkte Einstellung“", "If “Restricted setting”")}</h3>
    <ol class="steps"><li>${L("Tippe auf <b>Vision-App-Info</b>.", "Tap <b>Vision app info</b>.")}</li>
      <li>${L("Oben rechts die drei Punkte → <b>Eingeschränkte Einstellungen zulassen</b> (bei Samsung ganz unten auf der Seite).", "Three dots at the top right → <b>Allow restricted settings</b> (on Samsung at the bottom of the page).")}</li>
      <li>${L("Mit PIN oder Fingerabdruck bestätigen, dann Schritt 1 nochmal.", "Confirm with PIN or fingerprint, then step 1 again.")}</li></ol>
    <button class="btn" id="pInfo" style="width:100%">${L("Vision-App-Info", "Vision app info")}</button>
    ${info.brand && /xiaomi|redmi|poco/i.test(info.brand) ? `<p class="note">${L("Xiaomi: „Überlappende App blockiert“? Kurz von Gesten auf Tasten wechseln (Einstellungen → Display → Vollbild), Schalter an, zurückwechseln.", "Xiaomi: “overlapping app is blocking”? Switch from gestures to buttons for a moment (Settings → Display → Full screen display), switch on, change back.")}</p>` : ""}
    <p class="note">${L("Schaltet sich der Schalter von selbst aus? Akku-Einstellung für Vision auf „Uneingeschränkt“.", "Switch turns itself off? Set Vision's battery setting to “Unrestricted”.")}</p>`}
    <h3>${L("Beibringen", "Teach")}</h3>
    <p class="note">${L("Sag „Lass mich dir zeigen, wie man den Dunkelmodus einschaltet“, mach es einmal vor und tippe oben auf FERTIG. Danach reicht „Dunkelmodus einschalten“ – ohne KI.", "Say “Let me teach you to turn on dark theme”, do it once and press DONE at the top. After that “turn on dark theme” is enough – no AI needed.")}</p>
    ${store.lessons().map(l => `<div class="row2"><span>${esc(l.name)}<small>${l.steps.length} ${L("Schritte", "steps")}</small></span><button class="btn small danger" data-dl="${esc(l.name)}">✕</button></div>`).join("")}
    <button class="btn" data-close style="width:100%;margin-top:12px">${t("close")}</button>`, () => {
    $("#pOpen") && ($("#pOpen").onclick = () => native.call("pilotSettings"));
    $("#pInfo") && ($("#pInfo").onclick = () => native.call("settings", { page: "vision" }));
    $("#sheetBody").querySelectorAll("[data-dl]").forEach(b => b.onclick = () => { store.saveLessons(store.lessons().filter(l => l.name !== b.dataset.dl)); openPilot(); });
  });
}

// ------------------------------------------------------------------ Einstellungen
export async function openSettings(section) {
  if (section === "pilot") return openPilot();
  const s = store.settings();
  const info = await native.call("info");
  const notif = await native.call("noticeAccess", { open: false });
  sheet(`<h2>${L("Einstellungen", "Settings")}</h2>
    <button class="card" id="sKeys"><b>${L("KI und Schlüssel", "AI and keys")}</b><small>${L("Groq, Google, NVIDIA, OpenRouter …", "Groq, Google, NVIDIA, OpenRouter …")}</small></button>
    <button class="card" id="sGemma"><b>Gemma ${L("auf dem Handy", "on the phone")}</b><small>${L("Privat, offline", "Private, offline")}</small></button>
    <button class="card ${s.linked ? "ok" : ""}" id="sPc"><b>${L("Dein PC / Server", "Your PC / server")}</b><small>${s.linked ? esc(s.linked.host) : L("Nicht gekoppelt", "Not linked")}</small></button>
    <button class="card" id="sPilot"><b>Pilot ${L("& Beibringen", "& teaching")}</b><small>${L("In anderen Apps tippen lassen", "Let Vision tap in other apps")}</small></button>

    <h3>${L("Stimme und Sprache", "Voice and language")}</h3>
    <select class="field" id="sLang"><option value="">${L("Wie das Handy", "Like the phone")}</option><option value="de">Deutsch</option><option value="en">English</option></select>
    <div class="row2"><span>${L("Antworten vorlesen", "Read answers aloud")}<small>${L("Wenn du sprichst, antwortet Vision immer gesprochen.", "When you speak, Vision always answers aloud.")}</small></span>${sw("sSpeak", s.speak)}</div>
    <div class="row2"><span>${L("„Vision“ sagen zum Starten", "Say “Vision” to start")}<small>${L("Solange die App offen ist. Braucht etwas mehr Akku.", "While the app is open. Uses a bit more battery.")}</small></span>${sw("sWake", s.wake)}</div>
    <label class="label">${L("Tempo", "Speed")} <span id="rateV">${s.rate.toFixed(1)}</span></label>
    <input type="range" min="0.6" max="1.6" step="0.1" value="${s.rate}" id="sRate" style="width:100%">
    <select class="field" id="sVoice"><option value="">${L("Standardstimme", "Default voice")}</option></select>
    <button class="btn small" id="sTest">${L("Stimme testen", "Test voice")}</button>
    <p class="note">${L("Langer Druck auf den Kern = Gesprächsmodus (freihändig, Vision hört nach jeder Antwort wieder zu).", "Long-press the core = conversation mode (hands-free, Vision listens again after each answer).")}</p>

    <h3>${L("Gespräch", "Conversation")}</h3>
    <label class="label">${L("Dein Name", "Your name")}</label><input class="field" id="sName" value="${esc(s.name)}">
    <label class="label">${L("Dein Ort (Wetter, Briefing)", "Your town (weather, brief)")}</label><input class="field" id="sCity" value="${esc(s.city)}">
    <div class="row2"><span>${L("Ausführliche Antworten", "Detailed answers")}</span>${sw("sStyle", s.style === "detailed")}</div>

    <h3>${L("Benachrichtigungen", "Notifications")}</h3>
    <div class="row2"><span>${L("Vorlesen und antworten", "Read and reply")}<small>${notif.enabled ? "✓ " + L("erlaubt", "allowed") : L("Noch nicht erlaubt", "Not allowed yet")}</small></span><button class="btn small" id="sNotif">${notif.enabled ? L("Ändern", "Change") : L("Erlauben", "Allow")}</button></div>

    <h3>${L("Gedächtnis", "Memory")} (${store.memory().length})</h3>
    ${store.memory().slice(0, 30).map(m => `<div class="row2"><span>${esc(m.text)}</span><button class="btn small danger" data-mem="${m.id}">✕</button></div>`).join("") || `<p class="note">${L("Sag „Merk dir, dass …“", "Say “Remember that …”")}</p>`}

    <h3>${L("Routinen", "Routines")}</h3>
    ${store.routines().map(r => `<div class="row2"><span>${esc(r.name)}<small>${esc(r.steps.map(x => x.text).join(" · "))}</small></span><button class="btn small danger" data-rt="${esc(r.name)}">✕</button></div>`).join("") || `<p class="note">${L("Sag z. B. „Wenn ich Filmabend sage: Lautstärke 40, Taschenlampe aus und öffne Netflix.“", "Say e.g. “When I say movie time, volume 40, turn off the flashlight and open Netflix.”")}</p>`}

    <h3>${L("Über und Hilfe", "About and help")}</h3>
    <p class="note">Vision ${esc(info.version)} · ${esc(info.brand)} ${esc(info.model)} · Android SDK ${info.sdk}</p>
    <button class="btn" id="sUpd" style="width:100%;margin-bottom:8px">${L("Nach Updates suchen", "Check for updates")}</button>
    <button class="btn" id="sHelp" style="width:100%;margin-bottom:8px">${L("Anleitung", "Guide")}</button>
    <button class="btn" id="sAssist" style="width:100%;margin-bottom:8px">${L("Als Standard-Assistent festlegen", "Set as default assistant")}</button>
    <button class="btn" data-close style="width:100%">${t("close")}</button>`, () => {
    $("#sKeys").onclick = () => openKeys();
    $("#sGemma").onclick = () => openGemma();
    $("#sPc").onclick = () => openLink();
    $("#sPilot").onclick = () => openPilot();
    $("#sLang").value = s.lang;
    $("#sLang").onchange = e => { store.setSettings({ lang: e.target.value }); applyLang(); renderLog(); openSettings(); };
    $("#sSpeak").onchange = e => store.setSettings({ speak: e.target.checked });
    $("#sWake").onchange = async e => {
      if (e.target.checked && !(await native.call("permission", { name: "mic" }))) { e.target.checked = false; return; }
      store.setSettings({ wake: e.target.checked });
    };
    $("#sRate").oninput = e => { $("#rateV").textContent = (+e.target.value).toFixed(1); store.setSettings({ rate: +e.target.value }); };
    $("#sTest").onclick = () => speak(L("Hallo, ich bin Vision. Alle Systeme online.", "Hello, I'm Vision. All systems online."));
    native.call("voices", { lang: lang() }).then(v => {
      const sel = $("#sVoice"); if (!sel) return;
      for (const x of v) sel.insertAdjacentHTML("beforeend", `<option value="${esc(x.name)}">${esc(x.name.replace(/^[a-z]{2}-[a-z]{2}-x-/i, ""))}${x.net ? " ☁" : ""}</option>`);
      sel.value = s.voice;
      sel.onchange = e => store.setSettings({ voice: e.target.value });
    });
    $("#sName").onchange = e => store.setSettings({ name: e.target.value.trim() });
    $("#sCity").onchange = e => store.setSettings({ city: e.target.value.trim() });
    $("#sStyle").onchange = e => store.setSettings({ style: e.target.checked ? "detailed" : "short" });
    $("#sNotif").onclick = () => native.call("noticeAccess", { open: true });
    $("#sheetBody").querySelectorAll("[data-mem]").forEach(b => b.onclick = () => {
      localStorage.setItem("v:memory", JSON.stringify(store.memory().filter(m => String(m.id) !== b.dataset.mem))); openSettings();
    });
    $("#sheetBody").querySelectorAll("[data-rt]").forEach(b => b.onclick = () => { store.saveRoutines(store.routines().filter(r => r.name !== b.dataset.rt)); openSettings(); });
    $("#sUpd").onclick = async () => {
      $("#sUpd").textContent = "…";
      try {
        const u = await native.call("updateCheck");
        if (!u.newer) { $("#sUpd").textContent = t("update_none"); return; }
        $("#sUpd").textContent = t("update_new", { v: u.version }) + " " + L("Installieren", "Install");
        $("#sUpd").onclick = () => { toast(L("Lade herunter … Android fragt dann, ob es installieren darf.", "Downloading … Android will ask whether it may install.")); native.call("updateInstall", { url: u.url }).catch(e => toast(e.message)); };
      } catch { $("#sUpd").textContent = L("Keine Verbindung", "No connection"); }
    };
    $("#sHelp").onclick = () => native.call("openUrl", { url: "https://github.com/schmavis777-hue/Project-Vision/blob/main/docs/android" + (lang() === "de" ? "" : ".en") + ".md" });
    $("#sAssist").onclick = () => native.call("settings", { page: "assistant" });
  });
}

// ------------------------------------------------------------------ Chats
export function openChats() {
  const list = store.chats();
  const cur = store.currentId();
  sheet(`<h2>Chats</h2>
    <button class="btn primary" id="cNew" style="width:100%;margin-bottom:12px">+ ${L("Neuer Chat", "New chat")}</button>
    ${list.map(c => `<div class="row2"><span data-open="${c.id}" style="cursor:pointer">${c.id === cur ? "▸ " : ""}${esc(c.title || L("Ohne Titel", "Untitled"))}<small>${new Date(c.updated).toLocaleString(lang() === "de" ? "de-CH" : "en-US", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })} · ${c.messages.length}${c.pcConv ? " · PC" : ""}</small></span>
      <button class="btn small" data-ren="${c.id}">✎</button><button class="btn small danger" data-del="${c.id}">✕</button></div>`).join("")}
    <p class="note">${L("Jeder Chat merkt sich nur sich selbst. Das Gedächtnis (Name, Vorlieben …) gilt überall.", "Each chat remembers only itself. Memory (name, preferences …) applies everywhere.")}</p>
    <button class="btn" data-close style="width:100%">${t("close")}</button>`, () => {
    $("#cNew").onclick = () => { newChat(); close(); };
    $("#sheetBody").querySelectorAll("[data-open]").forEach(b => b.onclick = () => { switchChat(b.dataset.open); close(); });
    $("#sheetBody").querySelectorAll("[data-ren]").forEach(b => b.onclick = () => {
      const n = window.prompt(L("Neuer Name", "New name"), store.chat(b.dataset.ren)?.title || ""); if (n != null) { store.renameChat(b.dataset.ren, n.trim()); openChats(); }
    });
    $("#sheetBody").querySelectorAll("[data-del]").forEach(b => b.onclick = () => { store.deleteChat(b.dataset.del); if (b.dataset.del === cur) switchChat(null); openChats(); });
  });
}
