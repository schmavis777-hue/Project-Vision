// Der Reaktor-Kern (wie im Vision-HUD): Ringe, Skalen, Segmente, Glühen. Zustände färben und bewegen ihn.
const COLORS = {
  idle: "79,216,255", listening: "93,255,176", thinking: "79,216,255", speaking: "156,240,255",
  tool: "255,181,71", error: "255,77,94", offline: "111,168,189",
};

export function createOrb(canvas) {
  const ctx = canvas.getContext("2d");
  let state = "idle", level = 0, target = 0, t0 = performance.now(), raf = 0, visible = true;
  let col = COLORS.idle.split(",").map(Number), want = col.slice();

  function size() {
    const r = canvas.getBoundingClientRect();
    const dpr = Math.min(2, globalThis.devicePixelRatio || 1);
    canvas.width = Math.max(1, r.width * dpr); canvas.height = Math.max(1, r.height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  new ResizeObserver(size).observe(canvas);
  size();

  function ring(cx, cy, r, w, a, from = 0, to = Math.PI * 2) {
    ctx.beginPath(); ctx.arc(cx, cy, r, from, to);
    ctx.strokeStyle = `rgba(${col.join(",")},${a})`; ctx.lineWidth = w; ctx.stroke();
  }

  function draw(now) {
    raf = requestAnimationFrame(draw);
    if (!visible) return;
    const t = (now - t0) / 1000;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    const cx = w / 2, cy = h / 2, R = Math.min(w, h) / 2 * 0.92;
    for (let i = 0; i < 3; i++) col[i] += (want[i] - col[i]) * 0.08;
    level += (target - level) * 0.25;
    const speed = state === "thinking" || state === "tool" ? 2.4 : state === "listening" ? 1.2 : 0.4;
    const pulse = state === "speaking" ? 0.5 + 0.5 * Math.sin(t * 9) * (0.4 + level) : state === "listening" ? level : 0.15 + 0.1 * Math.sin(t * 2);
    ctx.clearRect(0, 0, w, h);

    // Glühen
    const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, R);
    g.addColorStop(0, `rgba(${col.join(",")},${0.55 + pulse * 0.35})`);
    g.addColorStop(0.18, `rgba(${col.join(",")},${0.22 + pulse * 0.2})`);
    g.addColorStop(0.5, `rgba(${col.join(",")},0.05)`);
    g.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2); ctx.fill();

    // Aussenring mit Skala
    ring(cx, cy, R * 0.96, 1, 0.35);
    ctx.save(); ctx.translate(cx, cy); ctx.rotate(t * 0.05 * speed);
    for (let i = 0; i < 120; i++) {
      const a = (i / 120) * Math.PI * 2, long = i % 10 === 0;
      ctx.beginPath(); ctx.moveTo(Math.cos(a) * R * (long ? 0.86 : 0.9), Math.sin(a) * R * (long ? 0.86 : 0.9));
      ctx.lineTo(Math.cos(a) * R * 0.93, Math.sin(a) * R * 0.93);
      ctx.strokeStyle = `rgba(${col.join(",")},${long ? 0.7 : 0.3})`; ctx.lineWidth = long ? 1.6 : 1; ctx.stroke();
    }
    ctx.restore();

    // Bögen, die sich drehen
    ring(cx, cy, R * 0.78, 3, 0.85, t * 0.6 * speed, t * 0.6 * speed + Math.PI * 0.6);
    ring(cx, cy, R * 0.78, 3, 0.85, t * 0.6 * speed + Math.PI, t * 0.6 * speed + Math.PI * 1.6);
    ring(cx, cy, R * 0.7, 1.2, 0.4, -t * 0.9 * speed, -t * 0.9 * speed + Math.PI * 1.3);

    // Segmente des Reaktors
    ctx.save(); ctx.translate(cx, cy); ctx.rotate(-t * 0.15 * speed);
    const n = 10, r1 = R * 0.38, r2 = R * 0.6 + pulse * R * 0.03;
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2, gap = 0.09;
      ctx.beginPath();
      ctx.arc(0, 0, r2, a + gap, a + (Math.PI * 2) / n - gap);
      ctx.arc(0, 0, r1, a + (Math.PI * 2) / n - gap, a + gap, true);
      ctx.closePath();
      ctx.fillStyle = `rgba(${col.join(",")},${0.12 + 0.18 * ((Math.sin(t * 3 + i) + 1) / 2) * (state === "idle" ? 0.4 : 1)})`;
      ctx.strokeStyle = `rgba(${col.join(",")},0.75)`; ctx.lineWidth = 1.2;
      ctx.fill(); ctx.stroke();
    }
    ctx.restore();

    // Kern
    ring(cx, cy, R * 0.3, 2, 0.9);
    const core = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 0.28);
    core.addColorStop(0, "rgba(240,252,255,0.95)");
    core.addColorStop(0.45, `rgba(${col.join(",")},${0.65 + pulse * 0.3})`);
    core.addColorStop(1, `rgba(${col.join(",")},0.08)`);
    ctx.fillStyle = core; ctx.beginPath(); ctx.arc(cx, cy, R * (0.26 + pulse * 0.03), 0, Math.PI * 2); ctx.fill();
  }
  raf = requestAnimationFrame(draw);
  document.addEventListener("visibilitychange", () => { visible = !document.hidden; });

  return {
    get state() { return state; },
    set(s) { state = COLORS[s] ? s : "idle"; want = COLORS[state].split(",").map(Number); if (s !== "listening") target = 0; },
    level(v) { target = Math.max(0, Math.min(1, v)); },
    stop() { cancelAnimationFrame(raf); },
  };
}
