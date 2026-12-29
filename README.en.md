<div align="center">

# 👁️ Project Vision

### Your personal AI assistant – smart, fast, installed in 2 minutes.

Talk to it, type to it, show it your screen or send it files. Vision searches the web, remembers what matters to you,
reminds you of things, controls your PC – and always asks before doing anything with consequences.

**Free · local-first · Windows, macOS, Linux · phone · English & German**

[🇩🇪 Deutsche Version](README.md)

<img src="docs/screenshots/en/answer.png" alt="Vision HUD with reactor core, an answer with a table and diagnostics" width="900">

</div>

---

## What you need

| | Required? | What for |
|---|---|---|
| **Windows 10/11** (or macOS / Linux) | yes | Vision runs on your PC |
| **Internet** | for the installation and cloud AI | Vision also works offline with Ollama |
| **One free API key** (NVIDIA, Groq or Gemini) | recommended | the "brain" in the cloud – fast and smart |
| **Python 3.10–3.13** | yes | the installer installs it for you on Windows |
| **Ollama** | optional | local AI as a backup without internet |
| **Microphone + speakers** | optional | to talk to Vision |
| ~2 GB free disk space | yes | 5 GB with the local AI |

You do **not** need Node.js, Rust, OmniRoute or any programming knowledge.

---

## Installation – step by step

### Step 1: Download Vision

1. On this page click **Code → Download ZIP**.
2. Right-click the ZIP → **Extract All …** and choose a permanent place, e.g. `C:\Users\YOURNAME\Vision` (not the Downloads folder – Vision runs from there).

### Step 2: Get a free API key

An API key is like a password that lets Vision use the AI in the cloud. One is enough; two make Vision more reliable. All three are free and need no credit card.

| Provider | Strength | Get your key | Starts with |
|---|---|---|---|
| **NVIDIA** | Nemotron 3.5 Lightning, fast and great with tools | [build.nvidia.com](https://build.nvidia.com) → open a model → **Get API Key** | `nvapi-` |
| **Groq** | extremely fast answers | [console.groq.com/keys](https://console.groq.com/keys) → **Create API Key** | `gsk_` |
| **Google Gemini** | very smart, understands images and your screen | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) → **Create API key** | `AIza` |

More free providers Vision supports (add them for extra reliability): **Z.ai** (GLM-4.7-Flash free, incl. an image model) · **SambaNova** (very fast DeepSeek/Llama) · **Cloudflare Workers AI** (10,000 neurons/day, also needs your account ID) · **Cohere** (trial key, 1,000 calls/month) · **Hugging Face** (small monthly credit). Keys: `ZAI_API_KEY`, `SAMBANOVA_API_KEY`, `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID`, `COHERE_API_KEY`, `HF_TOKEN`.

Copy the key somewhere safe for a moment and never share it.

### Step 3: Install

1. Double-click **`Install-Vision.cmd`** in the Vision folder.
2. If Windows says "Windows protected your PC": click **More info → Run anyway**.
3. If Python is missing, the installer installs it – confirm the Windows prompts with **Yes**.
4. Wait 1–3 minutes until "packages installed" appears.
5. The setup assistant asks a few questions. Type the answer and press **Enter** (Enter alone skips a question):

| Question | What to enter |
|---|---|
| Sprache / Language | **`en`** for English |
| What's your name? / Your city | your first name / e.g. London (for the weather) |
| NVIDIA_API_KEY, GROQ_API_KEY, GEMINI_API_KEY … | paste your key(s) from step 2 (right-click = paste), leave the others empty |
| Provider order | e.g. `nvidia,groq,gemini` – or leave empty |
| OmniRoute address | leave empty unless you already use OmniRoute |
| Local model | press Enter (see step 4) |
| Phone, Telegram, e-mail, calendar | leave empty for now (see "Extras") |
| Start Vision with your PC? | **Enter** = yes |

6. The installer puts a **Vision** shortcut on your desktop and starts Vision.

Your answers are stored in `C:\Users\YOURNAME\.vision\.env`. Run **`Setup-Vision.cmd`** any time to change them.

### Step 4 (optional): Local AI as a backup

With Ollama, Vision still answers without internet or when all free limits are used up – it switches automatically.

1. Install Ollama from [ollama.com/download](https://ollama.com/download).
2. Open the **Command Prompt** (Windows key, type `cmd`, Enter) and run: `ollama pull qwen3:4b`
3. Wait until the download (~2.5 GB) has finished.

### Step 5: Use Vision

A glowing orb appears in the bottom-right corner, plus an icon in the taskbar. Allow microphone access the first time Windows asks.

| How | What happens |
|---|---|
| Say **"Vision, what's the weather?"** | Vision listens in the background and answers out loud – even when you're in another app |
| **Ctrl+Alt+V** | talk right away, from any window (a beep = Vision is listening) |
| **Ctrl+Alt+Space** | open the quick-question window and type |
| Click the orb | quick-question window with a microphone button |
| Double-click the orb | the big HUD in your browser |
| Right-click the orb | menu: HUD, new chat, connect phone, live mode, autostart, quit |

Good first questions: *"What time is it?"* · *"Remind me about the tea in 10 minutes."* · *"Open YouTube."* · *"What's new in tech?"* · *"Write me a cover letter as a Word document."*

For actions with consequences (sending e-mail, overwriting files, shutting down the PC) Vision **always asks first** – nothing happens until you say "yes".

### Switch between English and German

HUD → ⚙ (top right) → **System → Settings → Language**: *English*, *Deutsch* or *Automatic* (Vision answers in the language you write in). The whole interface switches right away.

---

## Features

- 🧠 **Smart routing & fallback** – NVIDIA, Groq, Gemini, OpenRouter, Mistral, Anthropic, OpenAI, any OpenAI-compatible endpoint, OmniRoute and local Ollama. Rate limit or outage → the next provider answers automatically. Simple questions go to a fast model, hard ones to a strong one.
- 🔁 **Multi-step agent** – searches the web, reads pages, calculates exactly, uses several tools at once and checks its result.
- 💾 **Memory** – learns lasting facts about you automatically and brings the relevant ones into every answer. View and edit it in the HUD.
- 🗣️ **Voice** – hands-free "Vision, …" from any window, local speech recognition (Whisper), natural neural voices.
- 👁 **Live mode** – Vision watches your screen every few seconds and speaks up on its own when it notices something: an error, a bug in your code, a better chess move, a suspicious e-mail. Say *"Vision, watch my screen"*.
- 📎 **Send files** – PDF, Word, Excel, PowerPoint, CSV, text and code via 📎, drag & drop, phone or Telegram. *"Summarise this"*, *"Send it to Lea"*.
- 📧 **E-mail** (read + send with confirmation, any common provider), 📅 **calendar** (read + add events), 📝 **Word documents**, ⏰ **reminders**, 🌦 **weather**, 💻 **PC control** (apps, media, volume, clipboard, screen).
- 📱 **Phone app** – scan a QR code, add to the home screen, talk to Vision from your phone (same Wi-Fi).
- 🎛️ **Holographic HUD** – reactor core, live diagnostics, activity log, boot sequence – plus the floating desktop orb.
- 🔒 **Privacy & safety** – listens on localhost only, secrets are redacted before reaching a cloud model, every risky action needs your "yes", everything stays in `~/.vision`.

## Server mode – an old laptop as your Vision server

So Vision keeps running when your PC is off: an old laptop (or Raspberry Pi, mini PC) becomes the Vision server and runs 24/7. Your PC connects automatically whenever it's on.

| | Laptop server (always on) | + PC connected (when on) |
|---|---|---|
| Phone app, Telegram, voice | ✓ | ✓ |
| Reminders, morning briefing, memory | ✓ | ✓ |
| Web search, weather, e-mail, reading the calendar | ✓ | ✓ |
| Opening apps, media, screen, live mode | – | ✓ |
| Files on the PC, Word documents | – | ✓ |

**Set up the laptop (Debian/Ubuntu without a desktop):** log in on the laptop (directly or via `ssh`) and run:

```bash
sudo apt install -y git
git clone https://github.com/schmavis777-hue/Project-Vision.git
cd Project-Vision
sudo ./scripts/install-server.sh
```

The script installs everything, asks for your API keys and sets up a **system service**: Vision starts at boot, the laptop never sleeps and keeps running with the **lid closed**. At the end it shows a **QR code for your phone** and a **PC code** (`VISION-…`).

**Pair your PC (once):** on the Windows PC (Vision installed normally) open the command prompt in the Vision folder and run `.venv\Scripts\vision connect VISION-…your-code…` – or paste the code into the setup assistant at "PC code". Restart Vision; from now on the PC connects to the laptop by itself whenever it's running.

**Tips:** give the laptop a fixed IP in your router (DHCP reservation). Show the code again: `sudo -u YOURNAME vision server code`. Log: `journalctl -u vision -f`. Unpair: `vision disconnect`.

**Security:** the PC connects encrypted and checks the fingerprint of the laptop's certificate (certificate pinning). Without the secret code nobody can reach Vision. Actions with consequences are still confirmed before they run on the PC.

## Vision for Android (test version)

A real Android app – rebuilt from OpenUltron's Android test version, but easier to build and with more inside:

* **Thinks anywhere:** linked to your PC or laptop server (same AI, tools, jobs), otherwise with free keys (Groq, Google, NVIDIA, OpenRouter …) or fully offline with **Gemma on the phone**. If one fails, the next takes over.
* **Instant commands without AI:** open apps, alarms, timers, reminders, flashlight, volume, music, battery, weather, morning brief.
* **Messages:** "Read my notifications", "Reply to Lea that I'm on my way" – sent only after your yes.
* **Pilot:** taps and types in other apps for you. **Teach:** show it once, then it repeats without AI.
* **Camera**, **routines**, **conversation mode**, wake word "Vision", several chats, English/German, in-app updates.

<img src="docs/screenshots/en/android-home.png" alt="Vision on Android" width="230"> <img src="docs/screenshots/en/android-chat.png" alt="Instant commands" width="230">

**Install:** open the newest `Vision-…-arm64.apk` from the [releases](https://github.com/schmavis777-hue/Project-Vision/releases) on your phone. Step by step: **[Android guide](docs/android.en.md)**. GitHub builds the APK automatically on every change.

## Like Jarvis: Vision works on its own

Vision doesn't just wait for questions. It gets things done by itself, has a team and calls you when it needs your okay.

**Jobs** – just say it:
* "Check my mail every morning at 7, summarise what matters and draft replies."
* "Check every hour whether my shop is online. If not, call me right away."
* "A short daily report on weekdays at 17:30."

Vision turns that into a job and runs it on schedule, even at night. Afterwards it decides: **quiet** (nothing new), **report** (message in the HUD, on your phone and on Telegram) or **urgent** (phone call). The morning briefing includes what the team did overnight.

**Needs your yes.** If a job wants to do something with consequences (send an e-mail, write a file …), Vision calls you: *"For the job Check mail I need your okay: send an e-mail to Lea … Shall I do it?"* Say "yes" and it's done. Without a phone: buttons in the HUD under **Jobs**, or "yes 7" on Telegram. Nothing happens without your yes.

**The team.** For bigger tasks Vision hands subtasks to specialists that work in parallel and share **one memory**: `recherche` (research), `post` (mail & calendar), `schreiber` (writer), `analyst`. Your own specialists: a file `~/.vision/agents/NAME.md` with description, tools and role (example in [`vision/team.py`](vision/team.py)). Specialists only prepare – Vision acts, with your yes.

**Heartbeat.** With `VISION_HEARTBEAT_MINUTES=30` Vision goes through your checklist `~/.vision/HEARTBEAT.md` every 30 minutes (mail, calendar, whatever you want) and only speaks up when something matters.

**Quiet hours.** `VISION_QUIET_HOURS=22-7`: Vision won't call on its own at night (messages still arrive). An explicit "call me at 6" always works. Cost limit: at most 60 job runs per day (`VISION_MISSIONS_PER_DAY`).

**Best on the server laptop** – then Vision works around the clock, even when your PC is off.

## Call Vision – like Jarvis

Two ways to talk to Vision on the phone:

**1. Call mode in the app (free).** In the HUD or the phone app, tap the green 📞 button at the top. Then just talk like on a phone call: Vision listens, answers with its voice and automatically listens again. **Interrupt** Vision at any time by simply starting to speak. Works wherever the app works (at home on Wi-Fi, on the go with [Tailscale](https://tailscale.com)).

<img src="docs/screenshots/en/call.png" alt="Call mode in the HUD" width="800">

**2. A real phone number (Twilio, a few dollars a month).** Vision gets its own number. Call it from your phone – no internet, no app needed – and talk to Vision with all its tools. And **Vision calls you**:

* for reminders – "Call me tomorrow at 7, I need to catch the train" (or for *all* reminders, configurable),
* for urgent live mode warnings (e.g. a phishing page, data about to be lost),
* right away when you say "call me" or tap **TO MY PHONE** in call mode.

### Set up the phone number (about 15 minutes)

1. Create an account at [twilio.com/try-twilio](https://www.twilio.com/try-twilio) (trial credit included).
2. **Buy a number:** Console → *Phone Numbers* → *Buy a number*. A US local number is about $1.15/month and available instantly. Many European numbers (Switzerland, Germany …) need ID + proof of address once ("Regulatory Bundle").
3. Copy **Account SID** and **Auth Token** from the console home page.
4. Run `Setup-Vision.cmd` (on the server laptop: `sudo -u YOURNAME vision setup`) → answer `y` at **Phone** and enter the SID, token, Twilio number and **your** mobile number. A PIN is recommended.
5. Restart Vision. Done – Vision registers its address at Twilio by itself.
6. Test: `vision call test` → your phone rings. Then call the Twilio number.

Twilio needs a public address to reach Vision. Vision uses **cloudflared** for that (free, no account, no router settings; `install-server.sh` installs it, on Windows: `winget install Cloudflare.cloudflared`). The address changes on every restart – Vision updates the Twilio number automatically. With your own domain you can use a fixed Cloudflare tunnel and set `VISION_PUBLIC_URL=https://vision.your-domain.com`. Without cloudflared Vision can still **call you** (announcement only) but can't be called.

**Best on the server laptop**, so Vision can be reached around the clock.

**Security:** only your own number is accepted; everyone else hears "This number is private". Every request must be signed by Twilio. Because caller IDs can be faked, there's an optional **PIN** (keypad). The tunnel only points to a tiny phone server (port 8767) – the HUD, phone app and memory are not reachable from outside. Risky actions still ask for your "yes". At most 4 outgoing calls per hour (`VISION_CALL_MAX_PER_HOUR`).

| Setting in `.env` | Meaning |
|---|---|
| `VISION_CALL_REMINDERS=marked` | `marked` = only when you say "call me" · `all` = every reminder · `off` |
| `VISION_CALL_ON_LIVE=urgent` | call for urgent live mode warnings (`off` = never) |
| `VISION_CALL_PIN=` | PIN you type after calling |
| `VISION_CALL_LANGUAGE=en-US` | speech recognition on the phone |
| `VISION_CALL_TTS=edge` | `edge` = Vision's own voice · `twilio` = Twilio voice |

## Settings

| What | Where |
|---|---|
| Language, provider order, local-first, local model | HUD → System → Settings |
| Everything else | `C:\Users\YOURNAME\.vision\.env` – see [`.env.example`](.env.example) |
| Fallback order | `VISION_PROVIDER_ORDER=nvidia,groq,gemini` (Ollama always comes last) |
| Private mode | `VISION_PREFER_LOCAL=1` (local AI first) and `VISION_SCREEN_CLOUD=0` (screenshots never leave your PC) |

## Extras (optional)

| Feature | What you need | Line in `.env` |
|---|---|---|
| Read and send e-mail | your address and an **app password** (Gmail: myaccount.google.com → Security → App passwords; Outlook: account.microsoft.com → Security) | `EMAIL_ADDRESS=` and `EMAIL_PASSWORD=` |
| Read your calendar | the secret iCal address (Google Calendar → Settings → your calendar → "Secret address in iCal format") | `GOOGLE_CALENDAR_ICS=` |
| Telegram on your phone | a bot token from @BotFather; then send `/start` to your bot – it tells you your chat ID | `TELEGRAM_BOT_TOKEN=` and `TELEGRAM_CHAT_ID=` |
| OmniRoute | OmniRoute already running on your PC | `OMNIROUTE_URL=http://127.0.0.1:20128` |
| Morning briefing | a time | `VISION_BRIEFING_TIME=07:30` |

**Phone app:** right-click the orb → **Connect phone** → **Turn on** → scan the QR code → confirm the "not private" warning once (your PC made its own certificate so the microphone works) → save it to your home screen.

## Troubleshooting

`Pruefen-Vision.cmd` ("check Vision") tests every AI provider and shows what's missing.

| Problem | Fix |
|---|---|
| "No AI model reachable" | run `Pruefen-Vision.cmd`; if no provider shows ✓, add a key again (`Setup-Vision.cmd`) or start Ollama |
| A provider shows ✗ HTTP 401 | the key was copied wrong – paste it again |
| A provider shows ✗ HTTP 404 | the model name changed – Vision automatically uses the next provider |
| Vision doesn't react to "Vision" | Windows Settings → Privacy → Microphone → allow desktop apps. The very first time, Vision downloads the speech model (~500 MB) |
| No sound | check your speakers; in the HUD turn on the speaker icon (top right) |
| The orb is gone | taskbar icon → "Show/hide widget", or double-click the **Vision** desktop shortcut |
| Stop starting with Windows | right-click the orb → untick "Start with my PC" |
| More details about an error | open `C:\Users\YOURNAME\.vision\vision.log` |

**Uninstall:** turn off autostart, quit Vision, then delete the Vision folder and `C:\Users\YOURNAME\.vision`.

## Commands

```text
vision desktop         floating orb + tray (recommended on Windows)
vision                 server + HUD in the browser
vision chat            chat in the terminal
vision ask "…"         one question, one answer
vision setup           setup assistant
vision doctor          check everything
vision autostart on    start with your PC
vision phone on        connect your phone (shows the QR code)
vision server          server mode (old laptop) – runs 24/7
vision connect CODE    pair this PC with the server
vision call            phone status · vision call test = Vision calls you
```

## Developers

```bash
pip install -e ".[all,dev]"
pytest
```

Add a tool in six lines – drop a file into `~/.vision/plugins/`:

```python
from vision.tools import tool

@tool
def roll_dice(sides: int = 6) -> str:
    """Rolls a die with `sides` sides."""
    import random
    return str(random.randint(1, sides))
```

Connect MCP servers (GitHub, Notion, Home Assistant …) via `~/.vision/mcp.json` – see [`examples/mcp.json`](examples/mcp.json).

## Credits

Inspired by **[OpenUltron](https://github.com/codeWithNitish01/OpenUltron)** and the underlying **[OpenJarvis](https://github.com/open-jarvis/OpenJarvis)** (Stanford Hazy Research & Scaling Intelligence Lab). Vision is an independent re-implementation and not affiliated with these projects. Fonts: Orbitron, Rajdhani, Share Tech Mono (SIL Open Font License).

License: [Apache 2.0](LICENSE)
