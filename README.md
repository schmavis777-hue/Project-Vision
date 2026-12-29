<div align="center">

# 👁️ Project Vision

### Dein persönlicher KI-Assistent – klüger, schneller, in 2 Minuten installiert.

Sprich mit ihm, schreib ihm, zeig ihm deinen Bildschirm. Vision sucht im Web, merkt sich, was dir wichtig ist,
erinnert dich an Dinge, steuert deinen PC – und fragt immer, bevor es etwas mit Folgen tut.

**Kostenlos · lokal-first · Windows, macOS, Linux · Handy · Deutsch & Englisch**

[🇬🇧 English version & installation guide](README.en.md)

<img src="docs/screenshots/antwort.png" alt="Vision HUD mit Reaktor-Kern, Antwort mit Tabelle und Diagnose-Anzeigen" width="900">

</div>

---

## Was ist neu gegenüber OpenUltron?

Vision ist eine komplette Neuentwicklung, inspiriert von [OpenUltron](https://github.com/codeWithNitish01/OpenUltron).
Statt ~1000 Dateien, Rust, Node/Vite-Build und einem separaten Router-Dienst: **ein einziges Python-Paket**.

| | OpenUltron | **Vision** |
|---|---|---|
| Installation | uv + Node 22 + Rust + npm-Build + OmniRoute einrichten + Combo anlegen | **Doppelklick auf `Install-Vision.cmd`** (oder `pip install -e .`) |
| Zusatzdienste | OmniRoute (Port 20128), Vite-Devserver (5173) | **keine** – Router und HUD sind eingebaut |
| KI-Anbieter | NVIDIA + OpenRouter über OmniRoute | **Groq, Gemini, OpenRouter, NVIDIA, Mistral, Anthropic, OpenAI, eigener Endpunkt, Ollama** – automatisch erkannt |
| Ausfallsicherheit | Fallback in OmniRoute | **Circuit-Breaker** pro Modell: Rate-Limit → sofort nächster Anbieter, mit Rückkehr |
| Modellwahl | ein Combo-Modell | **Smart-Routing:** schnelles Modell für Alltag, starkes für schwierige Aufgaben, Vision-Modell für Bilder – plus automatische Eskalation |
| Agent | ein Werkzeugaufruf, dann Antwort | **Mehrstufige Agenten-Schleife**, parallele Werkzeuge, Selbstreparatur kaputter Aufrufe |
| Gedächtnis | Framework-Backends, manuell | **Lernt automatisch** Fakten über dich, aktualisiert/löscht veraltete, holt relevante Erinnerungen in jede Antwort |
| Lange Gespräche | werden abgeschnitten | **werden automatisch zusammengefasst** |
| Bestätigung | nur für E-Mails (fest verdrahtet) | **für jede riskante Aktion** (Mail, Datei schreiben, Herunterfahren, Code, MCP …) |
| Erweitern | Framework-Registry | **`@tool`-Decorator**, Plugins-Ordner, **MCP-Server** per JSON |
| Bilder | Bildschirm über lokales Modell | Bildschirm **und** Bilder per Drag & Drop / Einfügen / Bildschirm teilen |
| Desktop | Orb nur Windows | **Widget + Tray auf Windows, macOS, Linux**, Autostart für alle drei |

---

## ⚡ Schnellstart

### Windows (empfohlen)

1. Oben auf **Code → Download ZIP** klicken und entpacken (oder `git clone https://github.com/schmavis777-hue/Project-Vision.git`).
2. **`Install-Vision.cmd` doppelklicken.** Der Installer
   * installiert Python, falls nötig,
   * richtet alles in einem eigenen `.venv` ein,
   * fragt nach deinem Namen, deiner Stadt und einem kostenlosen API-Key,
   * fragt, ob Vision **mit Windows starten** soll,
   * legt eine **Desktop-Verknüpfung** an und startet das Widget.

Danach: **Vision-Kugel unten rechts anklicken** → Frage eintippen. Doppelklick öffnet das große HUD.

### macOS / Linux

```bash
./scripts/install.sh
.venv/bin/vision desktop        # Widget + Tray
# oder
.venv/bin/vision                # HUD im Browser
```

### Für Entwickler

```bash
pip install -e ".[all]"   # oder nur: pip install -e .   (Minimalversion, 4 Abhängigkeiten)
vision setup
vision
```

### Welchen API-Key brauche ich?

Einen reicht, alle sind kostenlos:

| Anbieter | Stärke | Key holen |
|---|---|---|
| **Groq** | blitzschnell (Antwort in < 0,5 s) | [console.groq.com/keys](https://console.groq.com/keys) |
| **Google Gemini** | sehr klug, sieht Bilder & Bildschirm | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) |
| OpenRouter | viele `:free`-Modelle | [openrouter.ai/keys](https://openrouter.ai/keys) |
| NVIDIA NIM | Nemotron-Modelle | [build.nvidia.com](https://build.nvidia.com) |
| Z.ai (GLM) | GLM-4.7-Flash dauerhaft gratis, auch Bildmodell | [z.ai](https://z.ai/manage-apikey/apikey-list) |
| SambaNova | sehr schnell (DeepSeek, Llama) | [cloud.sambanova.ai](https://cloud.sambanova.ai/apis) |
| Cloudflare Workers AI | 10'000 Neurons/Tag (+ Account-ID) | [dash.cloudflare.com](https://dash.cloudflare.com/profile/api-tokens) |
| Cohere | Trial-Key, 1000 Aufrufe/Monat | [dashboard.cohere.com](https://dashboard.cohere.com/api-keys) |
| Hugging Face | viele Modelle, kleines Guthaben | [huggingface.co](https://huggingface.co/settings/tokens) |

**Tipp:** Groq + Gemini zusammen = schnell *und* klug *und* ausfallsicher.
**Ganz ohne Internet?** [Ollama](https://ollama.com) installieren, `ollama pull qwen3:4b` – Vision nutzt es automatisch.

### Sprache

HUD → ⚙ → **System → Einstellungen → Sprache**: *Deutsch*, *English* oder *Automatisch* (Vision antwortet in der Sprache, in der du schreibst). Die ganze Oberfläche, das Widget, der Einrichtungsassistent und die Antworten stellen sich um. Oder in der `.env`: `VISION_LANGUAGE=en`.

### Reihenfolge & Fallback

Vision fragt die Anbieter in dieser Reihenfolge und springt bei Ausfall, Rate-Limit oder fehlendem Internet automatisch weiter:

1. **OmniRoute** – falls `OMNIROUTE_URL` gesetzt ist (deine bestehende OpenUltron-Combo funktioniert unverändert)
2. **Cloud-Anbieter** mit API-Key: Groq → Gemini → Anthropic → OpenAI → Mistral → NVIDIA → OpenRouter → eigener Endpunkt
3. **Ollama lokal** – der letzte Rettungsanker, funktioniert komplett offline

Am einfachsten im HUD unter **System → Einstellungen** (Reihenfolge, „Zuerst lokal“, lokales Modell). `VISION_PREFER_LOCAL=1` dreht das um (erst lokal, Cloud nur als Reserve). **Jeder OpenAI-kompatible Dienst** (LM Studio, vLLM, LocalAI, Together, DeepSeek, Firmen-Gateway …) geht über `CUSTOM_BASE_URL` + `CUSTOM_API_KEY` + `CUSTOM_MODEL`.

`vision doctor` prüft danach jeden Anbieter und zeigt die Antwortzeit.

---

## 🖥️ Desktop-Widget & Autostart

```bash
vision desktop              # schwebende Kugel + Tray-Icon
vision desktop --voice      # zusätzlich freihändig: „Vision, …“
vision autostart on         # mit Windows / macOS / Linux starten
vision autostart off
```

### Sprechen oder tippen – aus jedem Fenster

Vision reagiert auch, wenn du gerade in einem anderen Programm bist (Browser, Word, Spiel …):

| Weg | So geht's |
|---|---|
| 🗣️ **„Vision, …“ sagen** | Im Desktop-Modus hört Vision automatisch im Hintergrund mit (lokal, nichts geht ins Internet). Nach der Antwort kannst du 8 Sekunden lang ohne „Vision“ weiterfragen. Abschalten: `VISION_WAKE=0` |
| ⌨️ **Strg+Alt+V** | systemweit: sofort sprechen, Piepton = Vision hört zu |
| ⌨️ **Strg+Alt+Leertaste** | systemweit: Schnellfrage-Fenster öffnen und lostippen |
| 🎤 im Schnellfrage-Fenster / Strg+M im HUD | Mikrofon-Knopf |

Gesprochene Fragen werden **laut beantwortet**, getippte als Text. Ist das Fenster zu, erscheint die Antwort als Blase neben der Kugel.

| Aktion | Was passiert |
|---|---|
| **Klick** auf die Kugel | Schnellfrage-Fenster – tippen oder 🎤 drücken, Antwort erscheint live daneben |
| **Doppelklick** | großes HUD im Browser |
| **Ziehen** | Kugel verschieben (Position wird gemerkt) |
| **Rechtsklick** | Menü: HUD, neues Gespräch, *Mit dem PC starten*, Beenden |
| Tray-Icon | dasselbe Menü + Widget ein-/ausblenden |

Die Kugel zeigt live, was Vision gerade tut: **cyan** = bereit, **grün** = hört zu, **violett** = denkt, **lila mit Text** = benutzt ein Werkzeug, **pulsierend** = spricht.
Erinnerungen und das Morgen-Briefing erscheinen als Hinweis neben der Kugel.

Autostart nutzt unter Windows den Registry-Eintrag `HKCU\…\Run` (keine Adminrechte, kein Konsolenfenster), unter macOS einen LaunchAgent und unter Linux `~/.config/autostart`.

---

## 📱 Handy-Version

Vision läuft auf deinem PC – dein Handy wird zur Fernbedienung mit Mikrofon, Sprachausgabe und allen Funktionen. Gespräche, Gedächtnis und Erinnerungen sind auf beiden Geräten dieselben.

1. Am PC: Rechtsklick auf die Kugel → **📱 Handy verbinden** (oder `vision phone on`)
2. Den QR-Code mit der Handy-Kamera scannen (gleiches WLAN)
3. Die Warnung „Verbindung nicht privat“ einmal bestätigen – das Zertifikat hat dein PC selbst erstellt, damit das Mikrofon im Handy-Browser funktioniert
4. Als App speichern: iPhone → Teilen → „Zum Home-Bildschirm“ · Android → ⋮ → „App installieren“

Technik: zweiter Server auf Port 8766 mit HTTPS, Zugriff nur mit geheimem Token aus dem QR-Code, die Kopplungsseite ist nur am PC selbst erreichbar. „Neuen QR-Code erstellen“ sperrt alle bisherigen Handys. Unterwegs ohne WLAN: Telegram-Bot oder [Tailscale](https://tailscale.com).

## 👁 Live-Modus – Vision schaut mit

Vision schaut alle paar Sekunden auf deinen Bildschirm und **meldet sich von selbst**, wenn ihm etwas auffällt: eine Fehlermeldung, ein Bug im Code, ein besserer Schachzug, eine verdächtige Mail. Bei normalem Arbeiten bleibt es still.

- **Einschalten:** „Vision, schau mit“ · „Achte auf Fehler in meinem Code“ · Auge-Symbol im HUD · Rechtsklick auf die Kugel → Live-Modus
- **Ausschalten:** „Live-Modus aus“ · „Hör auf mitzuschauen“ · nochmal aufs Auge · schaltet sich nach 60 Minuten selbst ab
- **Versteht den Zusammenhang:** Während der Live-Modus läuft, weiß Vision, was auf deinem Bildschirm ist. „Wie behebe ich das?“ funktioniert ohne Erklärung.
- **Spart Gratis-Limits:** Nur wenn sich der Bildschirm wirklich verändert, geht ein Bild an die KI (höchstens 90 pro Stunde, `VISION_LIVE_MAX_CALLS`).
- **Sichtbar:** Solange er läuft, leuchtet oben rechts **● LIVE** und an der Kugel ein roter Punkt.
- **Privat:** Mit `VISION_SCREEN_CLOUD=0` und einem lokalen Bildmodell (`VISION_OLLAMA_VISION_MODEL=qwen2.5vl:3b`) verlässt kein Bild deinen PC.

<img src="docs/screenshots/live-modus.png" alt="Live-Modus meldet einen Fehler im Terminal" width="800">

## 🖧 Server-Modus – alter Laptop als Vision-Server

Damit Vision auch läuft, wenn dein PC aus ist: Ein alter Laptop (oder Raspberry Pi, Mini-PC) wird zum Vision-Server und läuft rund um die Uhr. Dein PC verbindet sich automatisch, sobald er an ist.

| | Laptop-Server (immer an) | + PC verbunden (wenn an) |
|---|---|---|
| Handy-App, Telegram, Sprache | ✓ | ✓ |
| Erinnerungen, Morgen-Briefing, Gedächtnis | ✓ | ✓ |
| Websuche, Wetter, E-Mail, Kalender lesen | ✓ | ✓ |
| Apps öffnen, Medien, Bildschirm, Live-Modus | – | ✓ |
| Dateien auf dem PC, Word-Dokumente | – | ✓ |

### Laptop mit Debian (ohne Desktop) einrichten

1. Am Laptop anmelden (direkt oder per `ssh`) und Vision holen:
   ```bash
   sudo apt install -y git
   git clone https://github.com/schmavis777-hue/Project-Vision.git
   cd Project-Vision
   sudo ./scripts/install-server.sh
   ```
2. Das Skript installiert alles, fragt nach deinen API-Keys und richtet einen **Systemdienst** ein: Vision startet beim Hochfahren automatisch, der Laptop geht nie in den Ruhezustand und läuft auch mit **zugeklapptem Deckel** weiter.
3. Am Ende zeigt es einen **QR-Code fürs Handy** und einen **PC-Code** (`VISION-…`).

### PC koppeln (einmalig)

Auf dem Windows-PC (Vision normal installiert) im Vision-Ordner die Eingabeaufforderung öffnen und eingeben:

```bat
.venv\Scripts\vision connect VISION-…dein-Code…
```

Oder beim Einrichtungsassistenten (`Setup-Vision.cmd`) bei „PC-Code“ einfügen. Danach Vision neu starten – ab jetzt verbindet sich der PC von selbst mit dem Laptop, sobald er läuft. Die Kugel, Strg+Alt+V und „Vision, …“ funktionieren wie gewohnt.

**Tipps:** Gib dem Laptop im Router eine feste IP-Adresse (DHCP-Reservierung). Code erneut anzeigen: `sudo -u DEINNAME vision server code`. Log: `journalctl -u vision -f`. Kopplung aufheben: `vision disconnect`.

**Sicherheit:** Der PC verbindet sich verschlüsselt und prüft den Fingerabdruck des Laptop-Zertifikats (Certificate Pinning). Ohne den geheimen Code kommt niemand an Vision heran. Aktionen mit Folgen werden weiterhin bestätigt, bevor sie am PC ausgeführt werden.

## 📱 Vision für Android (Testversion)

Eine echte Android-App – nachgebaut nach der Android-Testversion von OpenUltron, aber einfacher zu bauen und mit mehr drin:

* **Denkt überall:** gekoppelt mit deinem PC oder Laptop-Server (gleiche KI, Werkzeuge, Aufträge), sonst mit Gratis-Schlüsseln (Groq, Google, NVIDIA, OpenRouter …) oder ganz offline mit **Gemma auf dem Handy**. Fällt einer aus, springt der nächste ein.
* **Sofortbefehle ohne KI:** Apps öffnen, Wecker, Timer, Erinnerungen, Taschenlampe, Lautstärke, Musik, Akku, Wetter, Morgenbriefing.
* **Nachrichten:** „Lies meine Benachrichtigungen“, „Antworte Lea, dass ich unterwegs bin“ – gesendet wird erst nach deinem Ja.
* **Pilot:** tippt und schreibt in anderen Apps für dich. **Beibringen:** einmal vormachen, danach ohne KI wiederholen.
* **Kamera**, **Routinen**, **Gesprächsmodus**, „Vision“-Wort, mehrere Chats, Deutsch/Englisch, Updates in der App.

<img src="docs/screenshots/android-home.png" alt="Vision auf Android" width="230"> <img src="docs/screenshots/android-chat.png" alt="Sofortbefehle" width="230">

**Installieren:** auf dem Handy die neuste `Vision-…-arm64.apk` von den [Releases](https://github.com/schmavis777-hue/Project-Vision/releases) öffnen. Schritt für Schritt: **[Anleitung für Android](docs/android.md)**. Die APK baut GitHub bei jeder Änderung automatisch.

## 🤖 Wie Jarvis: Vision arbeitet selbstständig

Vision wartet nicht nur auf Fragen. Es erledigt Dinge von selbst, hat ein Team und ruft dich an, wenn es dein Okay braucht.

**Aufträge** – sag es einfach:
* „Prüf jeden Morgen um 7 meine Mails, fass Wichtiges zusammen und entwirf Antworten.“
* „Schau jede Stunde, ob mein Shop erreichbar ist. Wenn nicht, ruf mich sofort an.“
* „Werktags um 17:30 einen kurzen Tagesbericht.“

Vision legt daraus einen Auftrag an und erledigt ihn nach Zeitplan, auch nachts. Danach entscheidet es selbst: **still** (nichts Neues), **melden** (Nachricht im HUD, auf dem Handy und per Telegram) oder **dringend** (Anruf). Im Morgen-Briefing erzählt Vision, was das Team über Nacht erledigt hat.

**Braucht dein Ja.** Will ein Auftrag etwas mit Folgen tun (Mail senden, Datei schreiben …), ruft Vision dich an: *„Für den Auftrag Mails sichten brauche ich dein Okay: E-Mail an Lea senden … Soll ich das machen?“* Sagst du „ja“, wird es erledigt. Ohne Telefon: Knöpfe im HUD unter **Aufträge** oder per Telegram „ja 7“. Ohne dein Ja passiert nichts.

**Das Team.** Für grössere Aufgaben gibt Vision Teilaufgaben an Spezialisten weiter, die parallel arbeiten und sich **ein Gedächtnis** teilen: `recherche`, `post` (Mails & Termine), `schreiber`, `analyst`. Eigene Spezialisten: eine Datei `~/.vision/agents/NAME.md` mit Beschreibung, Werkzeugen und Rolle (Beispiel in [`vision/team.py`](vision/team.py)). Spezialisten bereiten nur vor – handeln tut Vision, mit deinem Ja.

**Herzschlag.** Mit `VISION_HEARTBEAT_MINUTES=30` geht Vision alle 30 Minuten deine Checkliste `~/.vision/HEARTBEAT.md` durch (Mails, Termine, was du willst) und meldet sich nur, wenn etwas wichtig ist.

**Ruhezeit.** `VISION_QUIET_HOURS=22-7`: Nachts ruft Vision nicht von selbst an (Nachrichten kommen trotzdem). Ein ausdrückliches „Ruf mich um 6 an“ gilt immer. Kostenbremse: höchstens 60 Auftrags-Läufe pro Tag (`VISION_MISSIONS_PER_DAY`).

<img src="docs/screenshots/auftraege.png" alt="Aufträge, Freigabe und Team im HUD" width="800">

**Am besten auf dem Server-Laptop** – dann arbeitet Vision rund um die Uhr, auch wenn der PC aus ist.

## 📞 Vision anrufen – wie Jarvis

Zwei Arten, mit Vision zu telefonieren:

**1. Anruf-Modus in der App (gratis).** Im HUD oder in der Handy-App oben auf den grünen 📞-Knopf tippen. Dann einfach reden wie am Telefon: Vision hört zu, antwortet mit seiner Stimme und hört danach automatisch wieder zu. Du kannst Vision jederzeit **unterbrechen**, indem du einfach losredest. Funktioniert überall, wo die App läuft (zu Hause im WLAN, unterwegs mit [Tailscale](https://tailscale.com)).

<img src="docs/screenshots/anruf-handy.png" alt="Anruf-Modus auf dem Handy" width="280">

**2. Echte Telefonnummer (Twilio, kostet ein paar Franken im Monat).** Vision bekommt eine eigene Nummer. Du rufst sie von deinem Handy an – auch ohne Internet, ohne App – und redest mit Vision. Vision kann alles wie sonst: Wetter, Mails vorlesen und schreiben, Termine, Erinnerungen, am PC Programme öffnen (mit „Ja“-Bestätigung). Und **Vision ruft dich an**:

* bei Erinnerungen – „Ruf mich morgen um 7 an, ich muss zum Zug“ (oder bei *allen* Erinnerungen, einstellbar),
* bei dringenden Warnungen im Live-Modus (z. B. Phishing-Seite, Datenverlust droht),
* sofort, wenn du sagst „Ruf mich an“ oder im Anruf-Modus auf **AUFS HANDY** tippst.

### Telefonnummer einrichten (ca. 15 Minuten)

1. Konto bei [twilio.com/try-twilio](https://www.twilio.com/try-twilio) erstellen (Testguthaben inklusive).
2. **Nummer kaufen:** Console → *Phone Numbers* → *Buy a number*. Eine Schweizer Nummer kostet etwa 1.15 $/Monat + 1 Rappen pro Minute, braucht aber einmal **Ausweis + Adressnachweis** („Regulatory Bundle“, Freigabe dauert ein paar Tage). Sofort und ohne Unterlagen geht eine US-Nummer – dann zahlst du aber Auslandsgespräche bei deinem Handy-Anbieter.
3. Auf der Startseite der Console **Account SID** und **Auth Token** kopieren.
4. `Setup-Vision.cmd` (bzw. auf dem Laptop `sudo -u DEINNAME vision setup`) → bei **Telefon** mit `j` antworten und SID, Token, Twilio-Nummer und **deine** Handynummer eintragen. PIN empfohlen.
5. Vision neu starten. Fertig – Vision trägt seine Adresse selbst bei Twilio ein.
6. Testen: `vision call test` → dein Handy klingelt. Dann die Twilio-Nummer anrufen.

Damit Twilio Vision erreicht, braucht es eine öffentliche Adresse. Dafür nutzt Vision **cloudflared** (gratis, ohne Konto, ohne Router-Einstellungen; `install-server.sh` installiert es, unter Windows: `winget install Cloudflare.cloudflared`). Die Adresse ändert sich bei jedem Neustart – Vision aktualisiert die Twilio-Nummer automatisch. Wer eine eigene Domain hat, kann einen festen Cloudflare-Tunnel nehmen und `VISION_PUBLIC_URL=https://vision.deine-domain.ch` setzen. Ohne cloudflared kann Vision dich trotzdem **anrufen** (nur ansagen), aber nicht angerufen werden.

**Am besten auf dem Server-Laptop**, dann ist Vision rund um die Uhr erreichbar.

**Sicherheit:** Nur deine eigene Nummer wird angenommen, alle anderen hören „Diese Nummer ist privat“. Jede Anfrage muss von Twilio unterschrieben sein (Signaturprüfung). Weil Rufnummern gefälscht werden können, gibt es zusätzlich die **PIN** (Tastatur). Der Tunnel zeigt nur auf einen kleinen Telefon-Server (Port 8767) – HUD, Handy-App und Gedächtnis sind von aussen nicht erreichbar. Riskante Aktionen fragen wie immer nach deinem „Ja“. Höchstens 4 ausgehende Anrufe pro Stunde (`VISION_CALL_MAX_PER_HOUR`).

| Einstellung in `.env` | Bedeutung |
|---|---|
| `VISION_CALL_REMINDERS=marked` | `marked` = nur wenn du „ruf mich an“ sagst · `all` = bei jeder Erinnerung · `off` |
| `VISION_CALL_ON_LIVE=urgent` | bei dringenden Live-Modus-Warnungen anrufen (`off` = nie) |
| `VISION_CALL_PIN=` | PIN, die du nach dem Anrufen eintippst |
| `VISION_CALL_LANGUAGE=de-DE` | Spracherkennung am Telefon (z. B. `de-CH`, `en-US`) |
| `VISION_CALL_TTS=edge` | `edge` = Visions eigene Stimme · `twilio` = Twilio-Stimme |

## 🎛️ Holografisches HUD

Das HUD sieht aus wie ein Sci-Fi-Interface aus dem Kino: ein **rotierender Reaktor-Kern** in der Mitte, der auf jeden Zustand reagiert (cyan = bereit, grün = hört zu, bernstein = analysiert/arbeitet, pulsierend = spricht, rot = Störung), dazu Hex-Raster, Scanlinien, Eckwinkel-Rahmen und eine **Boot-Sequenz** beim Start.

* **Kopfleiste:** große Uhr mit Datum, Wetter deiner Stadt, CPU, aktiver KI-Kern, Verbindungsstatus
* **Links – Archiv:** alle Gespräche
* **Rechts – Diagnose:** Rundinstrumente für CPU, RAM und Akku, Systemwerte (Modell, Anbieter, Werkzeuge, Gedächtnis, Termine, Laufzeit) und ein **Live-Aktivitätsprotokoll**, das zeigt, welches Modul Vision gerade benutzt
* Leise UI-Signale beim Senden, Antworten und bei Erinnerungen
* Passt sich an Handy-Bildschirme an

Die Desktop-Kugel nutzt denselben Reaktor-Look.

<img src="docs/screenshots/widget.png" alt="Desktop-Widget in allen Zuständen" width="800">
<img src="docs/screenshots/handy.png" alt="Vision auf dem Handy" width="420">

## ✨ Funktionen

**🧠 Klüger**
* Mehrstufiges Denken mit Werkzeugen – z. B. *„Vergleiche die Preise vom iPhone in der Schweiz und Deutschland“* → sucht, liest Seiten, rechnet um, antwortet mit Quellen.
* Smart-Routing: einfache Fragen → schnelles Modell, komplexe → starkes Modell, Bilder → Vision-Modell. Kommt das kleine Modell nicht weiter, eskaliert Vision selbst.
* Rechnet nie im Kopf (exakter, sicherer Rechner), erfindet keine Adressen oder Quellen.
* Reasoning-Modelle (`<think>`) werden sauber ausgeblendet.

**💾 Gedächtnis**
* Lernt im Hintergrund dauerhafte Fakten (*„Ich bin Vegetarier“*, *„Meine Schwester heißt Lea“*) und aktualisiert sie, wenn sich etwas ändert.
* Holt vor jeder Antwort die passenden Erinnerungen (SQLite-Volltextsuche, keine GPU nötig).
* Im HUD unter 🧠 einsehen, hinzufügen, löschen.

**🗣️ Sprache**
* HUD: Mikrofon-Knopf, Vorlesen (satzweise, startet schon während die Antwort entsteht), **freihändiger Modus** („Vision, …“).
* Desktop: komplett lokale Erkennung mit faster-whisper, natürliche Neural-Stimmen (Deutsch & Englisch automatisch).
* Telegram: Sprachnachricht rein, Sprachnachricht raus.

**🧰 Werkzeuge** (eingebaut)

| Bereich | Werkzeuge |
|---|---|
| Wissen | Websuche, Webseiten lesen, Wetter (ohne Key), Rechner, Uhrzeit |
| Organisation | Erinnerungen & Timer (auch wiederkehrend), Kalender lesen (iCal-Link von Google/Outlook/Apple) und **Termine eintragen**, E-Mail lesen und **senden mit Anhang*** (Gmail, Outlook, GMX, web.de, Bluewin, iCloud, Yahoo, T-Online, eigener Server), Nachricht aufs Handy |
| Office | **Word-Dokumente erstellen** – Briefe, Bewerbungen, Berichte, Protokolle mit Überschriften, Listen, Tabellen; landen in `Dokumente/Vision` und öffnen sich in Word |
| PC | Apps/Websites öffnen, Musik & Lautstärke, Zwischenablage, Bildschirm verstehen, Systeminfo, Sperren, Herunterfahren* |
| Dateien | suchen, lesen (auch PDF & Word), schreiben* – nur in freigegebenen Ordnern |
| Code | Python/Shell ausführen* (standardmäßig aus) |

\* fragt immer erst nach deinem **Ja**.

**⚡ Sofort-Befehle** ohne KI (~5 ms): *„Wie spät ist es?“, „Timer 5 Minuten“, „lauter“, „nächster Song“, „öffne Spotify“*.

**🖼️ Sehen** – Bilder ins Chatfenster ziehen, mit Strg+V einfügen oder per 🖥️-Knopf den Bildschirm teilen.

**📎 Dateien schicken** – PDF, Word, Excel, PowerPoint, CSV, Text und Code per 📎-Knopf, Drag & Drop oder Telegram (auch vom Handy). Vision liest, fasst zusammen, rechnet nach, übersetzt – und kann die Datei weiterverwenden: „Schick das an Lea“. Uploads liegen in `~/.vision/uploads` und werden nach 30 Tagen gelöscht.

**🔔 Proaktiv** – Erinnerungen kommen als Toast, Sprachausgabe, Desktop-Benachrichtigung und Telegram. Mit `VISION_BRIEFING_TIME=07:30` gibt's jeden Morgen Wetter, Termine und offene Erinnerungen.

---

## 🔒 Sicherheit & Privatsphäre

* Server lauscht nur auf `127.0.0.1`; Host- und Origin-Prüfung gegen CSRF/DNS-Rebinding. Im Netzwerk nur mit `VISION_TOKEN`.
* API-Keys, Kartennummern (mit Luhn-Prüfung), IBANs, Einmal-Codes und Passwörter werden aus Werkzeug-Ergebnissen **geschwärzt**, bevor ein Cloud-Modell sie sieht.
* Jede riskante Aktion wartet auf dein **Ja** (läuft nach 5 Minuten ab) und landet im Protokoll (HUD → Protokoll).
* Dateizugriff nur in freigegebenen Ordnern (Standard: Dokumente, Desktop, Downloads).
* Alle Daten liegen in `~/.vision/` (eine SQLite-Datei + `.env`).
* Wer Screenshots nie in die Cloud schicken will: `VISION_SCREEN_CLOUD=0` + lokales Vision-Modell in Ollama.

---

## 🔌 Erweitern

**Eigenes Werkzeug in 6 Zeilen** – Datei nach `~/.vision/plugins/` legen:

```python
from vision.tools import tool

@tool
def wuerfeln(seiten: int = 6) -> str:
    """Würfelt eine Zahl zwischen 1 und `seiten`."""
    import random
    return str(random.randint(1, seiten))
```

Typen und Docstring werden automatisch zum Schema fürs Modell. Mit `@tool(risky=True)` fragt Vision vorher nach. Siehe `examples/plugin_beispiel.py`.

**MCP-Server** (GitHub, Notion, Home Assistant, Dateisystem …) – `examples/mcp.json` nach `~/.vision/mcp.json` kopieren und anpassen. Werkzeuge erscheinen automatisch; ohne `"trusted": true` wird vor jedem Aufruf gefragt.

---

## ⌨️ Befehle

```text
vision                 Server + HUD im Browser
vision desktop         Widget + Tray (Windows-Empfehlung)
vision --voice         zusätzlich freihändiger Sprachmodus
vision chat            im Terminal chatten
vision ask "…"         eine Frage, eine Antwort (gut für Skripte)
vision setup           Einrichtungsassistent
vision doctor          alles prüfen
vision autostart on    mit dem PC starten
vision phone on        Handy verbinden (zeigt den QR-Code im Terminal)
vision server          Server-Modus (alter Laptop) – läuft rund um die Uhr
vision connect CODE    diesen PC mit dem Server koppeln
vision call            Telefon-Status · vision call test = Vision ruft dich an
```

Alle Einstellungen: siehe [`.env.example`](.env.example).

---

## 🏗️ Aufbau

```
vision/
├── agent.py      Gehirn: Kontext, Agenten-Schleife, Bestätigungen, Lernen, Zusammenfassen
├── llm.py        Multi-Provider-Router: Failover, Circuit-Breaker, Smart-Routing, Streaming
├── memory.py     SQLite: Gedächtnis (FTS5), Gespräche, Erinnerungen
├── tools/        Werkzeuge (builtin, web, pc, comms) + @tool-Registry
├── instant.py    Sofort-Befehle ohne KI
├── server.py     FastAPI: Chat (SSE), Events, Gedächtnis, Sprache
├── web/          HUD – eine HTML-Datei, kein Build-Schritt
├── desktop.py    Widget + Tray
├── autostart.py  Autostart für Windows/macOS/Linux
├── phone.py      Handy-Zugang: HTTPS-Zertifikat, Token, QR-Code
├── remote.py     Server-Modus: PC-Agent, Kopplung, Certificate Pinning
├── live.py       Live-Modus: Bildschirm beobachten, Hinweise von selbst
├── files.py      Dateien hochladen und lesen (PDF, Word, Excel, PowerPoint, Text)
├── voice.py      freihändiger Sprachmodus (lokal)
├── speech.py     Edge-Neural-TTS, faster-whisper
├── telegram.py   Telegram-Bot ohne Zusatzpaket
├── mcp.py        MCP-Client
└── scheduler.py  Erinnerungen & Morgen-Briefing
```

Tests: `pip install -e ".[dev]" && pytest` (Agent, Failover, Bestätigungen, Gedächtnis, Server-Sicherheit).

Docker (Server-Betrieb, z. B. auf einem NAS): `docker build -t vision . && docker run -p 8765:8765 -e VISION_TOKEN=geheim -e GROQ_API_KEY=… -v vision:/data vision`

---

## Danke

Inspiriert von **[OpenUltron](https://github.com/codeWithNitish01/OpenUltron)** (Nitish) und dem darunterliegenden **[OpenJarvis](https://github.com/open-jarvis/OpenJarvis)** (Stanford Hazy Research & Scaling Intelligence Lab). Vision ist eine eigenständige Neuimplementierung und nicht mit diesen Projekten verbunden.

Lizenz: [Apache 2.0](LICENSE)
