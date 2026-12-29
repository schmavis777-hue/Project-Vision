# Vision für Android – Anleitung

Alles, damit Vision auf deinem Handy läuft. Du brauchst keinen PC – mit PC oder Server wird es aber noch stärker.

**Einrichten:** [1. Installieren](#1-installieren) · [2. Wie Vision denkt](#2-wie-soll-vision-denken) · [3. Erste Worte](#3-sag-etwas) · [4. Pilot](#4-pilot-einschalten) · [5. PC koppeln](#5-pc-oder-server-koppeln)

**Benutzen:** [Befehle](#was-du-sagen-kannst) · [Benachrichtigungen](#nachrichten-hören-und-beantworten) · [Kamera](#kamera) · [Routinen](#routinen) · [Beibringen](#vision-etwas-beibringen) · [Stimme](#stimme-sprache-chats)

**Hilfe:** [Was dein Handy verlässt](#was-dein-handy-verlässt) · [Update](#update-und-entfernen) · [Probleme](#probleme-lösen)

<img src="screenshots/android-home.png" alt="Vision auf Android" width="260"> <img src="screenshots/android-chat.png" alt="Gespräch" width="260"> <img src="screenshots/android-setup.png" alt="Einrichtung" width="260">

## Was du brauchst

- Ein Handy mit Android 8 oder neuer (Pilot: Android 8+, empfohlen 11+), 64-Bit (fast alle Handys seit 2017).
- Etwa 5 Minuten und einen kostenlosen KI-Schlüssel – oder deinen PC/Server mit Vision.
- Internet – ausser du lädst Gemma aufs Handy.

Vision für Android ist eine **Testversion** und nicht im Play Store.

## 1. Installieren

1. Öffne auf dem Handy die [Releases-Seite](https://github.com/schmavis777-hue/Project-Vision/releases) und nimm die neuste **Vision für Android**.
2. Tippe unter **Assets** auf die Datei, die auf `arm64.apk` endet (ca. 30 MB).
3. Öffne die heruntergeladene Datei. Android fragt, ob dein Browser Apps installieren darf: erlauben, zurück, **Installieren**.
4. Öffne **Vision**.

**Samsung blockiert?** Einstellungen → Sicherheit und Datenschutz → **Auto Blocker** kurz aus, installieren, wieder ein.

**„Unbekannter Entwickler“ / Play Protect warnt?** Tippe auf **Mehr Details → Trotzdem installieren**. Die Testversion ist nicht bei Google registriert.

### Berechtigungen

| Berechtigung | Wofür | Wann |
|---|---|---|
| Apps installieren (für deinen Browser) | Die heruntergeladene Datei installieren | Einmal, Schritt 1 |
| Mikrofon | Mit Vision sprechen | Beim ersten Antippen des Kerns |
| Kamera | Fragen zu dem, was du siehst; QR-Code des PCs | Beim ersten Öffnen der Kamera |
| Benachrichtigungen | Erinnerungen anzeigen | Bei der ersten Erinnerung |
| Zugriff auf Benachrichtigungen | „Lies meine Nachrichten“, antworten | Nur wenn du es willst |
| Bedienungshilfe **Vision Pilot** | Bildschirm lesen und in anderen Apps tippen | Nur wenn du Pilot willst |

Ändern: Handy-Einstellungen → Apps → Vision → Berechtigungen.

## 2. Wie soll Vision denken?

Beim ersten Start fragt Vision danach. Du kannst später alles unter **Einstellungen** ergänzen – am besten zwei Wege, dann springt einer ein, wenn der andere nicht kann.

| Wahl | Gut für | Was du brauchst |
|---|---|---|
| **KI-Schlüssel (gratis)** | Die meisten | Ein Gratis-Konto bei Groq, Google, NVIDIA oder OpenRouter |
| **Auf diesem Handy** | Privat, offline | 2,5 GB im WLAN, am besten ab 6 GB Arbeitsspeicher |
| **PC oder Server koppeln** | Du nutzt Vision schon am PC oder auf dem Laptop-Server | Siehe [Schritt 5](#5-pc-oder-server-koppeln) |

### Gratis-Schlüssel holen

1. **KI-Schlüssel** → Dienst antippen → **Öffnen** und anmelden.
2. Schlüssel erstellen, beliebigen Namen geben, kopieren.
3. Zurück zu Vision → **Schlüssel einfügen**. Vision probiert ihn aus, bevor er gespeichert wird.

| Dienst | Knopf für einen neuen Schlüssel | Gut zu wissen |
|---|---|---|
| Groq | **Create API Key** | Sehr schnell, keine Karte nötig |
| Google Gemini | **Create API key** | Gut mit Fotos. Im Gratis-Plan darf Google Anfragen zur Verbesserung nutzen |
| NVIDIA | **Generate API Key** | Nemotron 3.5 Lightning (wie in OpenUltron), fragt evtl. nach der Handynummer |
| OpenRouter | **Create Key** | Viele Gratis-Modelle |
| Mistral, Z.ai, SambaNova | – | Weitere Gratis-Reserven |

Claude und OpenAI gehen auch, kosten aber Geld. Vision nutzt sie erst, wenn du **Bezahl-KIs erlauben** einschaltest und die Kostenwarnung bestätigst.

**Video oder Screenshot?** Schlüssel und Kopplungscode verdecken – wer sie sieht, kann sie benutzen.

### Gemma auf dem Handy

**Auf diesem Handy → Herunterladen (2,5 GB, im WLAN).** Du kannst Vision verlassen, der Download läuft weiter. Danach antwortet Gemma, wenn kein Internet oder kein Schlüssel da ist – oder immer, mit **Immer zuerst Gemma**. Privat, aber langsamer als eine Cloud-KI und braucht mehr Akku.

## 3. Sag etwas

Tippe auf den Kern (oder das Mikrofon unten), erlaube das Mikrofon und sag:

- „Stell einen Timer für 10 Minuten.“
- „Taschenlampe an.“
- „Wird es morgen regnen?“

Du kannst auch unten tippen. Antippen des Kerns während Vision spricht = unterbrechen.

**Gesprächsmodus:** Halte den Kern lange gedrückt – Vision hört nach jeder Antwort von selbst wieder zu, wie am Telefon. Nochmal lange drücken oder „Stopp“ beendet ihn.

**„Vision“ sagen:** Einstellungen → Stimme und Sprache → **„Vision“ sagen zum Starten** (solange die App offen ist).

**Assistent-Taste:** Einstellungen → **Als Standard-Assistent festlegen** → Vision wählen. Dann startet langes Drücken der Home-Taste Vision.

## 4. Pilot einschalten

Pilot tippt, schreibt und scrollt in anderen Apps für dich – z. B. „Pilot: öffne Spotify und spiel meine Playlist Chill“. Optional.

Android schützt diese Einstellung, deshalb meist in drei Teilen – nur einmal:

**Teil 1 – Schalter:** In Vision unten das Fadenkreuz → **Bedienungshilfen öffnen** → *Installierte* oder *Heruntergeladene Apps* → **Vision Pilot** → Schalter an → **Zulassen**. Klappt es: weiter zu Teil 3.

**Teil 2 – falls „Eingeschränkte Einstellung“ oder grauer Schalter:** **Vision-App-Info** → oben rechts drei Punkte → **Eingeschränkte Einstellungen zulassen** (Samsung neuere Modelle: ganz unten auf der Seite) → mit PIN/Fingerabdruck bestätigen → Teil 1 nochmal.

**Teil 3 – los:** Sag „Pilot: öffne die Uhr und stelle einen Wecker auf 7“. Oder frag ganz normal – Vision nimmt Pilot selbst, wenn es nötig ist.

| Handy | Pilot einschalten | Eingeschränkte Einstellungen |
|---|---|---|
| **Samsung** | Einstellungen > Eingabehilfe > Installierte Apps | Apps > Vision, unten oder drei Punkte |
| **Pixel, Motorola** | Einstellungen > Bedienungshilfen > Heruntergeladene Apps | Apps > Alle Apps > Vision > drei Punkte |
| **Xiaomi, Redmi, POCO** | Weitere Einstellungen > Bedienungshilfen > Heruntergeladene Apps | Apps > Apps verwalten > Vision > drei Punkte |
| **OnePlus, Oppo, Realme** | Bedienungshilfen > Installierte Apps | Apps > App-Info > Vision > drei Punkte |

**Sicherheit:** Pilot fragt, bevor er sendet, kauft, löscht, installiert oder bestätigt. Er tippt nie in Passwortfelder, blendet Kartennummern und Codes aus und bleibt aus Bank-, Bezahl- und Passwort-Apps draussen. **STOPP** oben beendet ihn sofort; nach 5 ruhigen Minuten und beim Sperren schaltet er sich aus. Er kann sich vertippen – schau ihm zu.

**Schalter geht von selbst aus?** Akku-Einstellung für Vision auf **Uneingeschränkt** (Samsung: Apps > Vision > Akku; Xiaomi zusätzlich **Autostart** an).

## 5. PC oder Server koppeln

Optional. Gekoppelt denkt das Handy mit dem Vision auf deinem PC oder Laptop-Server: gleiche KI, Werkzeuge, **Aufträge**, Mails, Kalender. Ist der PC aus, macht das Handy allein weiter.

1. Am PC/Server läuft Vision, der Handy-Zugang ist an (HUD → Handy-Symbol, oder `vision phone`).
2. Unterwegs: [Tailscale](https://tailscale.com/download) auf PC und Handy mit demselben Konto – nur deine Geräte kommen dran. Zu Hause reicht dasselbe WLAN.
3. Am PC auf der Handy-Seite den Abschnitt **🤖 Android-App koppeln** suchen.
4. In der App: Einstellungen → **Dein PC / Server** → **QR-Code scannen** → Ja.

Der QR-Code enthält Adresse, Zugangsschlüssel und den Fingerabdruck des PC-Zertifikats – die App vertraut genau diesem PC. Die **freien** KI-Schlüssel des PCs werden aufs Handy kopiert (Mail-, Telegram- und Telefon-Geheimnisse nie; Bezahl-Schlüssel nur, wenn du Bezahl-KIs erlaubst). Abschalten am PC: `VISION_PHONE_SHARE_KEYS=0`.

Handy-Befehle (Wecker, Taschenlampe, Nachrichten …) bleiben immer auf dem Handy. Sag **„… auf dem PC“**, um etwas am PC zu tun („Öffne Spotify auf dem PC“).

Handy verloren? Am PC auf der Handy-Seite **Neuen QR-Code erstellen** – alle Handys verlieren sofort den Zugang. Dann neue KI-Schlüssel erstellen.

## Was du sagen kannst

**Sofort, ohne KI und ohne Internet:**

| Du willst | Sag |
|---|---|
| App öffnen | „Öffne WhatsApp“ |
| Wecker, Timer | „Weck mich um halb 7“, „Timer 10 Minuten“ |
| Erinnerung | „Erinnere mich morgen um 8 daran, Mama anzurufen“ |
| Musik, Ton | „Pause“, „Nächstes Lied“, „Lautstärke 40“, „Leiser“ |
| Handy | „Taschenlampe an“, „Wie viel Akku?“, „Öffne die WLAN-Einstellungen“ |
| Anrufen | „Ruf 079 123 45 67 an“ (du drückst selbst auf Anrufen) |
| Nachrichten | „Lies meine Benachrichtigungen“, „Antworte Lea, dass ich unterwegs bin“ |
| Wetter | „Wetter morgen in Zürich“, „Wird es heute regnen?“ |
| Briefing | „Morgenbriefing für Bern“, danach nur „Morgenbriefing“ |
| Neuer Chat | „Neuer Chat“ |

**Mit KI:** alles andere – „Wer hat gestern gewonnen?“, „Erklär mir …“, „Merk dir, dass ich auf Ebene 3 parke“, „Was gibt es Neues bei der ETH?“, „Schreib Lea eine SMS, dass …“ (Vision bereitet sie vor, du sendest).

## Nachrichten hören und beantworten

1. „Lies meine Benachrichtigungen“. Beim ersten Mal öffnet Vision Androids eigene Seite: **Vision** einschalten, zurück, nochmal fragen.
2. „Hab ich Nachrichten von Lea?“ oder „Lies meine WhatsApp Nachrichten“.
3. „Antworte Lea, dass ich unterwegs bin“. Vision wiederholt Nachricht und Namen. Erst nach **„Ja“** oder **Senden** geht sie raus. Die Frage verfällt nach einer Minute.

Antworten geht, solange die Nachricht in den Benachrichtigungen steht. Login-Codes werden nie vorgelesen, Bank- und Passwort-Apps bleiben aussen vor, nichts wird gespeichert oder an eine KI geschickt.

## Kamera

Kamera-Knopf unten links → Handy auf etwas richten → Vorschlag antippen (**Was ist das?**, **Übersetze das**, **Lies das vor** …) oder auslösen und fragen. Nicht jede KI sieht Bilder; Google Gemini oder Gemma können es.

## Routinen

Ein Satz, mehrere Befehle:

1. „Wenn ich Filmabend sage: Lautstärke 40, Taschenlampe aus und öffne Netflix.“
2. Später einfach: „Filmabend.“

„Wenn ich nach Hause komme, …“ läuft mit „Ich bin zu Hause“ (genauso: gehen, Arbeit, Auto, „Gute Nacht“, „Guten Morgen“). „Was sind meine Routinen?“, „Was macht Filmabend?“, „Lösche die Routine Filmabend“. Eine App öffnen geht nur als letzter Schritt.

## Vision etwas beibringen

Einmal zeigen, danach ohne KI wiederholen (braucht Pilot):

1. „Lass mich dir zeigen, wie man den Dunkelmodus einschaltet.“
2. App öffnen und die Aufgabe einmal langsam machen. Oben zählt die Leiste jeden Schritt.
3. **FERTIG** drücken.
4. Ab jetzt: „Dunkelmodus einschalten“.

„Was hast du gelernt?“ listet alles. Passwörter, Codes und Kartennummern lernt Vision nie.

## Stimme, Sprache, Chats

- **Sprache:** Einstellungen → Stimme und Sprache: Deutsch, Englisch oder wie das Handy. Tempo und Stimme dort auch.
- **Vorlesen:** Gesprochene Fragen werden immer gesprochen beantwortet; getippte nur mit **Antworten vorlesen**.
- **Chats:** Menü oben links – neu, wechseln, umbenennen, löschen. Jeder Chat merkt sich nur sich selbst; das Gedächtnis (Name, Vorlieben) gilt überall.
- **Kurz oder ausführlich, dein Name, dein Ort:** Einstellungen → Gespräch.

## Was dein Handy verlässt

- Deine Frage geht nur an die KI, die gerade antwortet – oder an deinen gekoppelten PC. Mit Gemma bleibt alles auf dem Handy.
- Suchen gehen an DuckDuckGo/Wikipedia, News an Google News, dein Ort an Open-Meteo.
- Pilot schickt den Text auf dem Bildschirm an deine KI – Kartennummern und Codes werden vorher ausgeblendet.
- Benachrichtigungen liest das Handy selbst, nur wenn du fragst. Keine KI sieht sie.
- Sprache wird vom Spracherkennungsdienst deines Handys in Text verwandelt.
- Schlüssel sind mit dem Android-Keystore verschlüsselt, nicht im Backup und gehen nur an ihren eigenen Dienst.

## Update und entfernen

**Update:** Einstellungen → **Nach Updates suchen** → **Installieren**. Android fragt, ob Vision installieren darf. Einstellungen und Schlüssel bleiben. Vision schaut auch einmal am Tag selbst nach.

**Entfernen:** wie jede App deinstallieren – Schlüssel, Chats, Routinen und Gelerntes sind dann weg.

## Probleme lösen

| Problem | Lösung |
|---|---|
| „App nicht installiert“ | Prüfe, dass es die `arm64.apk` ist und genug Speicher frei ist. Eine ältere Testversion mit anderem Schlüssel zuerst deinstallieren. |
| Vision hört nicht | Einstellungen → Apps → Vision → Berechtigungen → Mikrofon. Keine Spracherkennung? „Speech Recognition & Synthesis“ von Google installieren. |
| Schlüssel wird nicht angenommen | Neuen Schlüssel erstellen und ganz kopieren. |
| KI besetzt / Limit erreicht | Kurz warten oder einen zweiten Gratis-Schlüssel hinzufügen. |
| Gemma bleibt bei 0 % | WLAN in Androids Einstellungen auf **Ohne Volumenbegrenzung** stellen (Hotspots zählen als begrenzt). |
| Gemma langsam oder schliesst sich | Zu wenig Arbeitsspeicher – lieber einen Gratis-Schlüssel nehmen. |
| Pilot-Schalter grau / „Eingeschränkte Einstellung“ | [Teil 2](#4-pilot-einschalten). |
| Pilot an, Vision fragt trotzdem | Vision Pilot in den Bedienungshilfen aus- und wieder einschalten. |
| „PC antwortet nicht“ | PC an, Vision läuft, Handy-Zugang an, gleiches WLAN oder Tailscale auf beiden. Notfalls neu koppeln. |

Fehler gefunden? [Issue auf GitHub](https://github.com/schmavis777-hue/Project-Vision/issues) – Schlüssel weglassen.

---

Vision für Android ist ein Nachbau der Android-Testversion von [OpenUltron](https://github.com/codeWithNitish01/OpenUltron) (Apache-2.0) – ohne Rust/Tauri, dafür mit Vision-Gehirn, Kopplung an PC/Server mit Zertifikat-Pinning, Wetter und Briefing ohne Schlüssel, Gesprächsmodus und mehr Gratis-KIs. Gemma 4 E2B läuft über Googles LiteRT-LM wie bei OpenUltron.
