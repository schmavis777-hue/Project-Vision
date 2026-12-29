// Pilot: die KI schaut auf den Bildschirm (Text-Baum, kein Foto) und tippt Schritt für Schritt bis zum Ziel.
import { native } from "./native.js";
import { lang } from "./i18n.js";

export const RISKY = /\b(senden|send|abschicken|posten|post|teilen|share|veröffentlichen|publish|kaufen|buy|bestellen|order|bezahlen|pay|checkout|zahlungspflichtig|löschen|delete|entfernen|remove|deinstallieren|uninstall|installieren|install|abonnieren|subscribe|überweisen|transfer|bestätigen|confirm|zustimmen|accept|anrufen|call)\b/i;

export function compact(screen) {
  return (screen.nodes || []).map(n => {
    const flags = [n.k && "tap", n.e && "edit", n.s && "scroll", n.x != null && (n.x ? "on" : "off"), n.p && "password"].filter(Boolean).join(",");
    const label = [n.t, n.d && n.d !== n.t ? `(${n.d})` : "", n.h ? `[${n.h}]` : ""].filter(Boolean).join(" ");
    return `${n.id}: ${n.c || ""}${flags ? " {" + flags + "}" : ""} ${label}`.trim();
  }).join("\n").slice(0, 7000);
}

export function parseAction(text) {
  const m = String(text || "").match(/\{[\s\S]*\}/);
  if (!m) return null;
  try { return JSON.parse(m[0]); } catch { return null; }
}

const SYSTEM = () => (lang() === "de" ? "" : "") +
  `You control an Android phone for the user through an accessibility service. Each turn you get the GOAL, the steps done so far and the current SCREEN as a list "id: class {flags} text (description) [hint]".
Reply with ONE JSON object only:
{"action":"tap|type|enter|scroll|back|home|open|wait|done|fail", "id":<node id>, "text":"<text to type>", "dir":"up|down|left|right", "app":"<app name for open>", "say":"<very short status for the user in ${lang() === "de" ? "German" : "English"}>"}
Rules: one action per turn. Prefer "open" to start an app. To type, use the id of an {edit} field. Never type into {password} fields, never handle passwords, codes or card numbers – answer "fail" instead. Stay out of banking and payment apps. When the goal is reached, answer {"action":"done","say":"<result>"}. If it is impossible, answer "fail" with the reason in "say".`;

/**
 * Pilot ausführen. deps: {ask(prompt, {system, json}), confirm(question), say(text), onStep(info), signal}
 * Gibt eine Zusammenfassung für die KI / den Nutzer zurück.
 */
export async function run(goal, deps) {
  const st = await native.call("pilotStatus");
  if (!st.enabled || !st.connected) return { ok: false, reason: "setup" };
  await native.call("pilotStart", { goal });
  let stopped = false;
  const off = native.on("pilot", d => { if (d.type === "stopped") stopped = true; });
  const history = [];
  try {
    for (let step = 0; step < 25; step++) {
      if (stopped || deps.signal?.aborted) return { ok: false, reason: "stopped" };
      await new Promise(r => setTimeout(r, step ? 900 : 1200));
      const screen = await native.call("pilotScreen");
      if (screen.blocked) return { ok: false, reason: "blocked" };
      const prompt = `GOAL: ${goal}\nDONE SO FAR:\n${history.slice(-8).join("\n") || "-"}\nAPP: ${screen.app || screen.pkg}\nSCREEN:\n${compact(screen)}`;
      const a = parseAction(await deps.ask(prompt, { system: SYSTEM(), json: true }));
      if (!a) { history.push("(invalid answer)"); continue; }
      if (a.say) deps.onStep?.(a.say);
      if (a.action === "done") return { ok: true, say: a.say || "" };
      if (a.action === "fail") return { ok: false, reason: "fail", say: a.say || "" };
      let res = { ok: true };
      if (a.action === "open") {
        res = await native.call("openApp", { name: a.app || "" });
      } else if (a.action === "wait") {
        await new Promise(r => setTimeout(r, 1500));
      } else {
        const node = (screen.nodes || []).find(n => n.id === a.id);
        const label = node ? (node.t || node.d || "") : "";
        if (a.action === "tap" && label && RISKY.test(label)) {
          const ok = await deps.confirm(label);
          if (!ok) return { ok: false, reason: "declined" };
        }
        res = await native.call("pilotAct", { action: a.action, id: a.id, text: a.text || "", dir: a.dir || "down" });
      }
      history.push(`${step + 1}. ${a.action}${a.id ? " #" + a.id : ""}${a.text ? ` "${a.text}"` : ""}${a.app ? " " + a.app : ""} → ${res.ok ? "ok" : "failed " + (res.msg || "")}`);
      if (res.msg === "blocked-app") return { ok: false, reason: "blocked" };
      if (res.msg === "stopped") return { ok: false, reason: "stopped" };
    }
    return { ok: false, reason: "fail", say: "" };
  } finally {
    off();
    await native.call("pilotStop").catch(() => {});
  }
}
