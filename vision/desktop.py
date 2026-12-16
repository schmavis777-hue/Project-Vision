"""Desktop-Modus: schwebendes Vision-Widget + Tray-Icon + Server im Hintergrund.

    vision desktop             Widget + Tray starten (ohne Konsolenfenster: pythonw -m vision desktop)
    vision desktop --voice     zusätzlich freihändig „Vision, …“

Widget-Bedienung:
* Linksklick        → Schnellfrage-Fenster: tippen ODER 🎤 drücken (Strg+M) und sprechen
                      – gesprochene Fragen werden laut beantwortet
* Doppelklick       → volles HUD im Browser
* Ziehen            → verschieben (Position wird gespeichert)
* Rechtsklick       → Menü (HUD, Vorlesen, Sprachmodus, Autostart, Beenden)

Nur tkinter (in Python enthalten); das Tray-Icon nutzt optional pystray + Pillow.
"""

from __future__ import annotations

import asyncio
import json
import math
import queue
import re
import sys
import threading
import time
import webbrowser
from typing import Any

import httpx

from . import autostart
from .config import settings


def L(de: str, en: str) -> str:  # noqa: N802
    """Text in der eingestellten Sprache."""
    from .i18n import lang
    return en if lang() == "en" else de

STATE_COLORS = {  # (Kern, Glühen)
    "idle": ("#4fd8ff", "#0e5a75"),
    "listening": ("#5dffd0", "#11705a"),
    "thinking": ("#ffb547", "#7a4a10"),
    "tool": ("#ffa03c", "#7a3f10"),
    "speaking": ("#7ff3ff", "#2a8aa0"),
    "error": ("#ff4d5e", "#7a1f2a"),
    "offline": ("#56618a", "#262c44"),
}
SIZE = 96
KEY = "#010203"  # Transparenzfarbe (Windows)


def _plain(md: str) -> str:
    """Markdown für die Textansicht vereinfachen: Tabellen als Zeilen, keine Formatzeichen."""
    out = []
    for line in md.split("\n"):
        if re.match(r"^\s*\|?\s*:?-{2,}", line):
            continue  # Tabellen-Trennlinie
        if line.strip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            line = "  ▸ " + "  ·  ".join(c for c in cells if c)
        line = re.sub(r"^#{1,3}\s*", "", line)
        line = re.sub(r"^\s*[-*]\s+", "  • ", line)
        line = re.sub(r"^>\s?", "  ", line)
        out.append(re.sub(r"\*\*|__|`{1,3}", "", line))
    return "\n".join(out)


def _base() -> str:
    from . import remote
    if remote.role() == "client":
        return remote.server_url()
    host = "127.0.0.1" if settings.host in {"0.0.0.0", "::"} else settings.host
    return f"http://{host}:{settings.port}"


def _headers() -> dict[str, str]:
    from . import remote
    if remote.role() == "client":
        return {"X-Vision-Token": remote.server_token()}
    return {"X-Vision-Token": settings.access_token} if settings.access_token else {}


def _hx() -> dict[str, Any]:
    """httpx-Optionen: im Client-Modus nur dem gepinnten Server-Zertifikat vertrauen."""
    from . import remote
    return remote.http_kwargs() if remote.role() == "client" else {}


def _prefs_path() -> Any:
    return settings.data_dir / "widget.json"


def _load_prefs() -> dict[str, Any]:
    try:
        return json.loads(_prefs_path().read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _save_prefs(p: dict[str, Any]) -> None:
    _prefs_path().write_text(json.dumps(p), encoding="utf-8")


# =============================================================================== Server
def start_server_thread(voice: bool) -> threading.Thread:
    import uvicorn

    def run() -> None:
        async def main() -> None:
            server = uvicorn.Server(uvicorn.Config("vision.server:app", host=settings.host, port=settings.port,
                                                   log_level="warning", access_log=False))
            tasks = [asyncio.create_task(server.serve())]
            if voice:
                from .voice import VoiceLoop  # lauscht systemweit, unabhängig vom aktiven Fenster

                async def report(state: str, label: str = "") -> None:
                    try:
                        async with httpx.AsyncClient(timeout=3, **_hx()) as c:
                            await c.post(f"{_base()}/api/state", json={"state": state, "label": label},
                                         headers=_headers())
                    except Exception:  # noqa: BLE001
                        pass

                async def voice_main() -> None:
                    await asyncio.sleep(2)
                    try:
                        vl = VoiceLoop(on_state=report)
                    except ImportError:
                        print("Sprachmodus braucht: pip install \"vision-assistant[voice]\"")
                        return
                    await vl.run()
                tasks.append(asyncio.create_task(voice_main()))
            await asyncio.gather(*tasks)
        asyncio.run(main())

    t = threading.Thread(target=run, daemon=True, name="vision-server")
    t.start()
    return t


def start_client_thread(voice: bool) -> threading.Thread:
    """Client-Modus: PC meldet seine Werkzeuge beim Server an; der Sprachmodus fragt den Server."""
    from . import remote

    def run() -> None:
        async def main() -> None:
            tasks = [asyncio.create_task(remote.run_agent())]
            if voice:
                from .voice import VoiceLoop

                async def report(state: str, label: str = "") -> None:
                    try:
                        async with httpx.AsyncClient(timeout=3, **_hx()) as c:
                            await c.post(f"{_base()}/api/state", json={"state": state, "label": label},
                                         headers=_headers())
                    except Exception:  # noqa: BLE001
                        pass

                async def voice_main() -> None:
                    try:
                        vl = VoiceLoop(on_state=report, remote=True)
                    except ImportError:
                        return
                    await vl.run()
                tasks.append(asyncio.create_task(voice_main()))
            await asyncio.gather(*tasks)
        asyncio.run(main())

    t = threading.Thread(target=run, daemon=True, name="vision-client")
    t.start()
    return t


# =============================================================================== Widget
class Widget:
    def __init__(self, voice: bool) -> None:
        import tkinter as tk
        self.tk = tk
        self.voice = voice
        self.prefs = _load_prefs()
        self.state = "offline"
        self.label = ""
        self.t0 = time.time()
        self.events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.conv: str | None = self.prefs.get("conv")
        self.panel: Any = None
        self.busy = False
        self.live = False

        root = self.root = tk.Tk()
        root.title("Vision")
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        if sys.platform == "win32":
            root.configure(bg=KEY)
            root.attributes("-transparentcolor", KEY)
            bg = KEY
        elif sys.platform == "darwin":
            root.configure(bg="systemTransparent")
            root.attributes("-transparent", True)
            bg = "systemTransparent"
        else:
            bg = "#05070d"
            root.configure(bg=bg)
            try:
                root.attributes("-alpha", 0.92)
            except tk.TclError:
                pass
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        x, y = self.prefs.get("x", sw - SIZE - 40), self.prefs.get("y", sh - SIZE - 90)
        x, y = min(max(0, x), sw - SIZE), min(max(0, y), sh - SIZE)
        root.geometry(f"{SIZE}x{SIZE + 18}+{x}+{y}")
        self.cv = tk.Canvas(root, width=SIZE, height=SIZE + 18, bg=bg, highlightthickness=0, bd=0)
        self.cv.pack()

        self._drag: tuple[int, int, float] | None = None
        self.cv.bind("<ButtonPress-1>", self._press)
        self.cv.bind("<B1-Motion>", self._move)
        self.cv.bind("<ButtonRelease-1>", self._release)
        self._dbl = 0.0
        self.cv.bind("<Double-Button-1>", self._double)
        self.cv.bind("<Button-3>", self._menu)
        self.cv.bind("<Button-2>", self._menu)  # macOS

        threading.Thread(target=self._listen, daemon=True).start()
        self._animate()
        self._pump()

    # ------------------------------------------------------------------ Zeichnen
    def _animate(self) -> None:
        """Reaktor-Kern im HUD-Stil: Tick-Ring, gegenläufige Segmente, Reaktor-Segmente, glühender Kern."""
        cv, t = self.cv, time.time() - self.t0
        cv.delete("all")
        core, glow = STATE_COLORS.get(self.state, STATE_COLORS["idle"])
        c = SIZE / 2
        spd = {"thinking": 4.0, "tool": 3.0, "speaking": 1.8, "listening": 1.5, "offline": 0.3}.get(self.state, 1.0)
        pulse = 1 + {"speaking": 0.07, "listening": 0.05}.get(self.state, 0.03) * math.sin(t * 5)
        # Hintergrundscheibe (damit es auf hellen Desktops lesbar bleibt)
        cv.create_oval(c - 46, c - 46, c + 46, c + 46, fill="#02101a", outline=glow, width=1)
        # Tick-Ring
        rot = t * 0.4 * spd
        for i in range(36):
            a = rot + i / 36 * 2 * math.pi
            r1, r2 = 43, (37 if i % 6 == 0 else 40)
            cv.create_line(c + r1 * math.cos(a), c + r1 * math.sin(a), c + r2 * math.cos(a), c + r2 * math.sin(a),
                           fill=core if i % 6 == 0 else glow, width=1)
        # gegenläufige Bogensegmente
        base = -math.degrees(t * 0.9 * spd)
        for start, ext in ((0, 70), (100, 50), (180, 95), (300, 40)):
            cv.create_arc(c - 33, c - 33, c + 33, c + 33, start=base + start, extent=ext, style="arc",
                          outline=core, width=3)
        if self.state in {"thinking", "tool"}:
            cv.create_arc(c - 28, c - 28, c + 28, c + 28, start=90, extent=-((t * 220) % 360), style="arc",
                          outline="#ffffff", width=1)
        # Reaktor-Segmente
        seg_rot = math.degrees(t * 0.3 * spd)
        for k in range(10):
            cv.create_arc(c - 23, c - 23, c + 23, c + 23, start=seg_rot + k * 36 + 4, extent=28, style="arc",
                          outline=glow, width=7)
        # Kern
        r = 13 * pulse
        cv.create_oval(c - r - 3, c - r - 3, c + r + 3, c + r + 3, fill=glow, outline="")
        cv.create_oval(c - r, c - r, c + r, c + r, fill=core, outline="")
        cv.create_oval(c - r * 0.45, c - r * 0.45, c + r * 0.45, c + r * 0.45, fill="#ffffff", outline="")
        text = self.label or {"offline": L("startet …", "starting …"), "thinking": L("analysiert", "analysing"),
                              "listening": L("hört zu", "listening"), "speaking": L("spricht", "speaking"),
                              "error": L("Störung", "fault")}.get(self.state, "")
        if self.live:
            if int(t * 1.25) % 2 == 0:
                cv.create_oval(c + 30, 8, c + 38, 16, fill="#ff4d5e", outline="")
            if not text:
                text = "● live"
        if text:
            cv.create_text(c, SIZE + 8, text=text.upper()[:18], fill=core, font=("Consolas", 7, "bold"))
        self.root.after(40, self._animate)

    # ------------------------------------------------------------------ Ziehen / Klicks
    def _press(self, e: Any) -> None:
        self._drag = (e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y(), time.time())
        self._moved = False

    def _move(self, e: Any) -> None:
        if self._drag:
            dx, dy, _ = self._drag
            self.root.geometry(f"+{e.x_root - dx}+{e.y_root - dy}")
            self._moved = True
            if self.panel:
                self._place_panel()

    def _release(self, e: Any) -> None:
        if self._moved:
            self.prefs.update(x=self.root.winfo_x(), y=self.root.winfo_y())
            _save_prefs(self.prefs)
        else:
            self.root.after(250, self._single_click)
        self._drag = None

    def _double(self, e: Any) -> None:
        self._dbl = time.time()
        self.open_hud()

    def _single_click(self) -> None:
        if time.time() - self._dbl > 0.5:
            self.toggle_panel()

    def _menu(self, e: Any) -> None:
        tk = self.tk
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label=L("Schnellfrage", "Quick question"), command=self.toggle_panel)
        m.add_command(label=L("🎤 Sprechen", "🎤 Speak"), command=self.listen)
        m.add_command(label=L("HUD öffnen", "Open HUD"), command=self.open_hud)
        m.add_command(label=L("📱 Handy verbinden", "📱 Connect phone"), command=self.open_pair)
        live = tk.BooleanVar(value=self.live)
        m.add_checkbutton(label=L("👁 Live-Modus (mitschauen)", "👁 Live mode (watch screen)"), variable=live, command=lambda: self.set_live(live.get()))
        m.add_command(label=L("Neues Gespräch", "New chat"), command=self.new_conv)
        m.add_separator()
        auto = tk.BooleanVar(value=autostart.is_enabled())
        m.add_checkbutton(label=L("Mit dem PC starten", "Start with my PC"), variable=auto,
                          command=lambda: autostart.set_enabled(auto.get(), voice=self.voice))
        m.add_separator()
        m.add_command(label=L("Beenden", "Quit"), command=self.quit)
        m.tk_popup(e.x_root, e.y_root)

    def open_hud(self) -> None:
        from . import remote
        url = _base().replace("127.0.0.1", "localhost") + "/"
        tok = remote.server_token() if remote.role() == "client" else settings.access_token
        if tok:
            url += f"?token={tok}"
        webbrowser.open(url)

    def set_live(self, on: bool) -> None:
        def run() -> None:
            try:
                r = httpx.post(f"{_base()}/api/live", headers=_headers(), json={"on": on}, timeout=15, **_hx())
                if r.status_code != 200:
                    msg = r.json().get("detail", "Live-Modus konnte nicht starten.")
                    self.call_soon(lambda: self.notify(L("Live-Modus", "Live mode"), msg))
            except Exception as exc:  # noqa: BLE001
                err = str(exc)
                self.call_soon(lambda: self.notify(L("Live-Modus", "Live mode"), err))
        threading.Thread(target=run, daemon=True).start()

    def open_pair(self) -> None:
        from . import remote
        if remote.role() == "client":
            self.notify(L("Handy verbinden", "Connect phone"),
                        L("Auf dem Server ausführen: vision server code", "Run on the server: vision server code"))
            return
        webbrowser.open(f"http://localhost:{settings.port}/pair")

    def new_conv(self) -> None:
        self.conv = None
        self.prefs["conv"] = None
        _save_prefs(self.prefs)
        if self.panel:
            self.out.configure(state="normal")
            self.out.delete("1.0", "end")
            self.out.configure(state="disabled")

    def quit(self) -> None:
        self.root.destroy()

    # ------------------------------------------------------------------ Schnellfrage-Fenster
    def toggle_panel(self) -> None:
        tk = self.tk
        if self.panel:
            self.panel.destroy()
            self.panel = None
            return
        p = self.panel = tk.Toplevel(self.root)
        p.overrideredirect(True)
        p.attributes("-topmost", True)
        p.configure(bg="#02101a", highlightbackground="#4fd8ff", highlightthickness=1)
        head = tk.Frame(p, bg="#02101a")
        head.pack(fill="x", padx=10, pady=(8, 0))
        tk.Label(head, text="VISION", fg="#4fd8ff", bg="#02101a", font=("Segoe UI", 9, "bold")).pack(side="left")
        tk.Button(head, text="✕", command=self.toggle_panel, fg="#8a96b8", bg="#02101a", bd=0,
                  activebackground="#02101a", activeforeground="#fff", cursor="hand2", relief="flat",
                  highlightthickness=0).pack(side="right")
        tk.Button(head, text="HUD ↗", command=self.open_hud, fg="#8a96b8", bg="#02101a", bd=0,
                  activebackground="#02101a", activeforeground="#fff", cursor="hand2", relief="flat",
                  highlightthickness=0).pack(side="right", padx=6)
        self.out = tk.Text(p, width=46, height=12, highlightthickness=0, wrap="word", bg="#02101a", fg="#e6ecff", bd=0,
                           insertbackground="#4fd8ff", font=("Segoe UI", 10), padx=10, pady=6)
        self.out.tag_configure("you", foreground="#8a96b8")
        self.out.tag_configure("tool", foreground="#ffb547")
        self.out.tag_configure("err", foreground="#ff6b81")
        self.out.pack(fill="both", expand=True)
        self.out.configure(state="disabled")
        row = tk.Frame(p, bg="#02101a")
        row.pack(fill="x", padx=10, pady=10)
        self.entry = tk.Entry(row, bg="#05202e", fg="#e6ecff", insertbackground="#4fd8ff", bd=0, highlightthickness=1,
                              highlightbackground="#0e5a75", highlightcolor="#4fd8ff",
                              font=("Segoe UI", 11), relief="flat")
        self.entry.pack(side="left", fill="x", expand=True, ipady=7)
        self.mic_btn = tk.Button(row, text="🎤" if sys.platform != "linux" else "MIC", command=self.listen, fg="#4fd8ff", bg="#05202e", bd=0,
                                 activebackground="#4fd8ff", activeforeground="#02101a", cursor="hand2",
                                 font=("Segoe UI Emoji", 11), width=3, relief="flat", highlightthickness=0)
        self.mic_btn.pack(side="left", padx=(6, 0), ipady=3)
        self.entry.bind("<Control-m>", lambda e: self.listen())
        self.entry.bind("<Return>", lambda e: self.ask(self.entry.get()))
        self.entry.bind("<Escape>", lambda e: self.toggle_panel())
        self._place_panel()
        p.after(50, self._grab_focus)

    def _grab_focus(self) -> None:
        """Fokus aus einem anderen Programm holen (Windows verhindert das sonst)."""
        if not self.panel:
            return
        try:
            self.panel.lift()
            self.panel.focus_force()
            if sys.platform == "win32":
                import ctypes
                hwnd = int(self.panel.wm_frame(), 16) if self.panel.wm_frame() else self.panel.winfo_id()
                user32 = ctypes.windll.user32  # type: ignore[attr-defined]
                user32.keybd_event(0x12, 0, 0, 0)          # Alt kurz drücken: erlaubt SetForegroundWindow
                user32.SetForegroundWindow(hwnd)
                user32.keybd_event(0x12, 0, 2, 0)
        except Exception:  # noqa: BLE001
            pass
        self.entry.focus_force()

    def open_panel(self) -> None:
        if not self.panel:
            self.toggle_panel()
        else:
            self._grab_focus()

    def _place_panel(self) -> None:
        self.panel.update_idletasks()
        w, h = self.panel.winfo_reqwidth(), self.panel.winfo_reqheight()
        x, y = self.root.winfo_x(), self.root.winfo_y()
        sw = self.root.winfo_screenwidth()
        px = x - w - 8 if x - w - 8 > 0 else min(x + SIZE + 8, sw - w)
        py = max(0, y + SIZE - h)
        self.panel.geometry(f"+{px}+{py}")

    def _write(self, text: str, tag: str = "") -> None:
        if not self.panel:
            return
        self.out.configure(state="normal")
        self.out.insert("end", text, tag)
        self.out.see("end")
        self.out.configure(state="disabled")

    def _token(self, piece: str) -> None:
        """Antwort live anzeigen; Markdown-Zeichen werden für die Textansicht entfernt."""
        if not self.panel:
            self._answer = (getattr(self, "_answer", None) or "") + piece
            return
        if getattr(self, "_answer", None) is None:
            self._write("Vision: ")
            self.out.mark_set("ans", "end-1c")
            self.out.mark_gravity("ans", "left")
            self._answer = ""
        self._answer += piece
        clean = _plain(self._answer)
        self.out.configure(state="normal")
        self.out.delete("ans", "end-1c")
        self.out.insert("end-1c", clean)
        self.out.see("end")
        self.out.configure(state="disabled")

    def call_soon(self, fn: Any) -> None:
        """Thread-sicher etwas im UI-Thread ausführen (z. B. aus dem Tray-Menü)."""
        self.events.put(("call", fn))

    # ------------------------------------------------------------------ Mikrofon
    def listen(self) -> None:
        """Ein Satz per Mikrofon: aufnehmen bis Stille, lokal erkennen, senden, Antwort vorlesen."""
        if self.busy or getattr(self, "_recording", False):
            return
        self._recording = True
        if self.panel:
            self.mic_btn.configure(bg="#ff4d5e", fg="#02101a")
        self._beep(880)
        self.state, self.label = "listening", L("hört zu", "listening")
        threading.Thread(target=self._listen_thread, daemon=True).start()

    def _listen_thread(self) -> None:
        try:
            import io as _io
            import wave

            import numpy as np
            import sounddevice as sd
        except ImportError:
            self.events.put(("call", lambda: self._mic_done(None, L("Mikrofon braucht", "Microphone needs") + ": pip install \"vision-assistant[voice]\"")))
            return
        rate, frame = 16000, 480
        chunks, voiced, silence, noise = [], 0, 0, 0.01
        try:
            with sd.InputStream(samplerate=rate, channels=1, dtype="float32", blocksize=frame) as st:
                for _ in range(int(15 * rate / frame)):  # max. 15 s
                    x, _ = st.read(frame)
                    x = x[:, 0]
                    e = float(np.sqrt(np.mean(x * x)) + 1e-9)
                    loud = e > max(noise * 3, 0.006)
                    if not loud and not voiced:
                        noise = 0.9 * noise + 0.1 * e
                    chunks.append(x.copy())
                    if loud:
                        voiced += 1
                        silence = 0
                    else:
                        silence += 1
                    if voiced > 8 and silence > 30:  # ~0,9 s Stille nach dem Sprechen
                        break
                    if not voiced and len(chunks) > 200:  # 6 s nichts gesagt
                        break
        except Exception as exc:  # noqa: BLE001
            msg = L("Mikrofon-Fehler", "Microphone error") + f": {exc}"
            self.events.put(("call", lambda: self._mic_done(None, msg)))
            return
        if voiced < 6:
            self.events.put(("call", lambda: self._mic_done(None, None)))
            return
        pcm = (np.clip(np.concatenate(chunks), -1, 1) * 32767).astype("<i2").tobytes()
        buf = _io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(pcm)
        try:
            r = httpx.post(f"{_base()}/api/transcribe", headers=_headers(), timeout=120,
                           files={"file": ("mic.wav", buf.getvalue(), "audio/wav")}, **_hx())
            text = r.json().get("text", "") if r.status_code == 200 else None
            err = None if r.status_code == 200 else r.json().get("detail", L("Spracherkennung fehlgeschlagen", "Speech recognition failed"))
        except Exception as exc:  # noqa: BLE001
            text, err = None, str(exc)
        self.events.put(("call", lambda: self._mic_done(text, err)))

    def _mic_done(self, text: str | None, err: str | None) -> None:
        self._recording = False
        if self.panel:
            self.mic_btn.configure(bg="#05202e", fg="#4fd8ff")
        self.state, self.label = "idle", ""
        if err:
            self._write(f"\n⚠ {err}\n", "err")
        elif text:
            self.ask(text, voice=True)

    @staticmethod
    def _beep(freq: int) -> None:
        if sys.platform == "win32":
            try:
                import winsound
                threading.Thread(target=winsound.Beep, args=(freq, 90), daemon=True).start()
            except Exception:  # noqa: BLE001
                pass

    def _speak(self, text: str) -> None:
        def run() -> None:
            try:
                r = httpx.post(f"{_base()}/api/tts", headers=_headers(), json={"text": text}, timeout=60, **_hx())
                if r.status_code != 200:
                    return
                import io as _io

                import av
                import numpy as np
                import sounddevice as sd
                cont = av.open(_io.BytesIO(r.content))
                res = av.AudioResampler(format="flt", layout="mono", rate=24000)
                pcm = [f.to_ndarray().reshape(-1) for fr in cont.decode(audio=0) for f in res.resample(fr)]
                if pcm:
                    self.events.put(("state", {"state": "speaking"}))
                    sd.play(np.concatenate(pcm), 24000)
                    sd.wait()
            except Exception:  # noqa: BLE001
                pass
            self.events.put(("state", {"state": "idle"}))
        threading.Thread(target=run, daemon=True).start()

    def ask(self, text: str, voice: bool = False) -> None:
        text = text.strip()
        if not text or self.busy:
            return
        if self.panel:
            self.entry.delete(0, "end")
            self._write(("\n\n" if self.out.get("1.0", "end").strip() else "") + f"{L('Du', 'You')}: {text}\n", "you")
        self.busy = True
        self._voice_reply = voice
        threading.Thread(target=self._ask_thread, args=(text, voice), daemon=True).start()

    def _ask_thread(self, text: str, voice: bool = False) -> None:
        try:
            with httpx.Client(timeout=httpx.Timeout(180, connect=5), **_hx()) as c:
                with c.stream("POST", f"{_base()}/api/chat", headers=_headers(),
                              json={"message": text, "conversation_id": self.conv,
                                    "channel": "voice" if voice else "chat"}) as r:
                    for line in r.iter_lines():
                        if line.startswith("data:"):
                            self.events.put(("chat", json.loads(line[5:])))
        except Exception as exc:  # noqa: BLE001
            self.events.put(("chat", {"type": "error", "text": str(exc)}))
        self.events.put(("chat", {"type": "_end"}))

    # ------------------------------------------------------------------ Ereignisse
    def _listen(self) -> None:
        """Server-Ereignisse (Zustand, Erinnerungen) per SSE empfangen, mit Wiederverbindung."""
        while True:
            try:
                with httpx.Client(timeout=httpx.Timeout(60, connect=3), **_hx()) as c:
                    with c.stream("GET", f"{_base()}/api/events", headers=_headers()) as r:
                        self.events.put(("state", {"state": "idle"}))
                        for line in r.iter_lines():
                            if line.startswith("data:"):
                                self.events.put(("server", json.loads(line[5:])))
            except Exception:  # noqa: BLE001
                self.events.put(("state", {"state": "offline"}))
                time.sleep(2)

    def _pump(self) -> None:
        try:
            while True:
                kind, ev = self.events.get_nowait()
                if kind == "state":
                    self.state, self.label = ev["state"], ""
                elif kind == "server":
                    if ev.get("type") == "state" and ev.get("state") == "said":
                        self.notify("Vision", _plain(ev.get("label", "")))
                    elif ev.get("type") == "state":
                        self.state, self.label = ev["state"], ev.get("label", "")
                    elif ev.get("type") == "live_state":
                        self.live = bool(ev.get("on"))
                    elif ev.get("type") in {"reminder", "briefing", "live"}:
                        self.notify(ev.get("title", "Vision"), ev.get("text", ""))
                elif kind == "chat":
                    t = ev.get("type")
                    if t == "conv":
                        self.conv = ev["id"]
                        self.prefs["conv"] = self.conv
                        _save_prefs(self.prefs)
                    elif t == "token":
                        self._token(ev["text"])
                    elif t == "tool_start":
                        self._write(f"⚙ {ev['label']} …\n", "tool")
                    elif t == "error":
                        self._write(f"⚠ {ev['text']}", "err")
                    elif t == "_end":
                        self.busy = False
                        answer = getattr(self, "_answer", None)
                        if answer and getattr(self, "_voice_reply", False):
                            self._speak(answer)
                        if answer and not self.panel:
                            self.notify("Vision", _plain(answer))
                        self._answer = None
                elif kind == "call":
                    ev()
        except queue.Empty:
            pass
        except self.tk.TclError:
            pass
        self.root.after(30, self._pump)

    def notify(self, title: str, text: str) -> None:
        tk = self.tk
        n = tk.Toplevel(self.root)
        n.overrideredirect(True)
        n.attributes("-topmost", True)
        n.configure(bg="#02101a", highlightbackground="#4fd8ff", highlightthickness=1)
        tk.Label(n, text=title, fg="#4fd8ff", bg="#02101a", font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=12, pady=(10, 0))
        tk.Label(n, text=text[:300], fg="#e6ecff", bg="#02101a", font=("Segoe UI", 10), wraplength=300,
                 justify="left").pack(anchor="w", padx=12, pady=(2, 10))
        n.update_idletasks()
        x = self.root.winfo_x() - n.winfo_reqwidth() - 8
        n.geometry(f"+{max(0, x)}+{max(0, self.root.winfo_y() - 20)}")
        n.bind("<Button-1>", lambda e: n.destroy())
        n.after(12000, n.destroy)
        if sys.platform == "win32":
            try:
                import winsound
                winsound.MessageBeep()
            except Exception:  # noqa: BLE001
                pass

    def run(self) -> None:
        self.root.mainloop()


# =============================================================================== Globale Tastenkürzel
HOTKEY_TALK = "Strg+Alt+V"     # sprechen – aus jedem Programm
HOTKEY_TYPE = "Strg+Alt+Leertaste"  # Schnellfrage-Fenster öffnen


def start_hotkeys(widget: Widget) -> str | None:
    """Systemweite Tastenkürzel. Windows: eingebaut (RegisterHotKey). macOS/Linux: mit pynput."""
    if sys.platform == "win32":
        def win_loop() -> None:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32  # type: ignore[attr-defined]
            mod = 0x0002 | 0x0001 | 0x4000  # CTRL | ALT | NOREPEAT
            ok1 = user32.RegisterHotKey(None, 1, mod, 0x56)   # V
            ok2 = user32.RegisterHotKey(None, 2, mod, 0x20)   # Leertaste
            if not (ok1 or ok2):
                return
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                if msg.message == 0x0312:  # WM_HOTKEY
                    widget.call_soon(widget.listen if msg.wParam == 1 else widget.open_panel)
        threading.Thread(target=win_loop, daemon=True, name="hotkeys").start()
        return _hotkey_hint()
    try:
        from pynput import keyboard
    except ImportError:
        return None
    keyboard.GlobalHotKeys({
        "<ctrl>+<alt>+v": lambda: widget.call_soon(widget.listen),
        "<ctrl>+<alt>+<space>": lambda: widget.call_soon(widget.open_panel),
    }).start()
    return _hotkey_hint()


def _hotkey_hint() -> str:
    return L("Strg+Alt+V = sprechen, Strg+Alt+Leertaste = tippen", "Ctrl+Alt+V = speak, Ctrl+Alt+Space = type")


# =============================================================================== Tray
def start_tray(widget: Widget) -> None:
    try:
        import pystray
        from PIL import Image, ImageDraw
    except ImportError:
        return
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((6, 6, 58, 58), fill=(124, 92, 255, 255))
    d.ellipse((14, 14, 50, 50), fill=(94, 231, 255, 255))
    d.ellipse((22, 18, 38, 34), fill=(232, 251, 255, 255))

    def ui(fn: Any) -> Any:
        return lambda icon, item: widget.call_soon(fn)

    menu = pystray.Menu(
        pystray.MenuItem(L("Schnellfrage", "Quick question"), ui(widget.toggle_panel), default=True),
        pystray.MenuItem(L("Sprechen", "Speak"), ui(widget.listen)),
        pystray.MenuItem(L("HUD öffnen", "Open HUD"), ui(widget.open_hud)),
        pystray.MenuItem(L("Handy verbinden", "Connect phone"), ui(widget.open_pair)),
        pystray.MenuItem(L("Live-Modus (mitschauen)", "Live mode (watch screen)"), lambda icon, item: widget.set_live(not widget.live),
                         checked=lambda item: widget.live),
        pystray.MenuItem(L("Widget ein-/ausblenden", "Show/hide widget"), ui(lambda: widget.root.withdraw()
                                                       if widget.root.state() == "normal" else widget.root.deiconify())),
        pystray.MenuItem(L("Mit dem PC starten", "Start with my PC"), lambda icon, item: autostart.set_enabled(not autostart.is_enabled(),
                                                                                         voice=widget.voice),
                         checked=lambda item: autostart.is_enabled()),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(L("Beenden", "Quit"), lambda icon, item: (icon.stop(), widget.call_soon(widget.quit))),
    )
    icon = pystray.Icon("vision", img, "Vision", menu)
    threading.Thread(target=icon.run, daemon=True).start()


def _voice_available() -> bool:
    import importlib.util
    return all(importlib.util.find_spec(m) for m in ("faster_whisper", "sounddevice", "numpy", "av"))


def main(voice: bool | None = None) -> None:
    # pythonw (ohne Konsole) hat kein stdout/stderr → in eine Logdatei umleiten
    if sys.stdout is None or sys.stderr is None:
        log_file = open(settings.data_dir / "vision.log", "a", encoding="utf-8", buffering=1)  # noqa: SIM115
        sys.stdout = sys.stderr = log_file
        import logging
        logging.basicConfig(stream=log_file, level=logging.INFO,
                            format="%(asctime)s %(name)s %(levelname)s %(message)s", force=True)
    try:
        import tkinter  # noqa: F401
    except ImportError:
        print("tkinter fehlt (Linux: sudo apt install python3-tk). Starte stattdessen: vision")
        return
    import os
    if voice is None or voice is False:
        # Standard: „Vision, …“ hört im Hintergrund mit, sobald die Sprachpakete installiert sind
        voice = bool(voice) or (os.environ.get("VISION_WAKE", "1") != "0" and _voice_available())
    from . import remote
    if remote.role() == "client":
        start_client_thread(voice)        # PC-Agent + Sprachmodus, alles läuft über den Server
    else:
        # Läuft schon ein Vision-Server? Dann nur das Widget starten.
        try:
            httpx.get(f"{_base()}/api/status", headers=_headers(), timeout=1.5)
        except Exception:  # noqa: BLE001
            start_server_thread(voice)
    w = Widget(voice)
    start_tray(w)
    keys = start_hotkeys(w)
    hints = []
    if voice:
        hints.append(L("Sag „Vision, …“ – auch aus jedem anderen Fenster", "Say “Vision, …” – from any window"))
    if keys:
        hints.append(keys)
    if hints:
        w.root.after(2500, lambda: w.notify(L("Vision ist bereit", "Vision is ready"), "\n".join(hints)))
    w.run()
