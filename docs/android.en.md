# Vision for Android – guide

Everything you need to run Vision on your phone. You don't need a PC – but with a PC or server it gets even stronger.

**Set up:** [1. Install](#1-install) · [2. How Vision thinks](#2-how-should-vision-think) · [3. First words](#3-say-something) · [4. Pilot](#4-switch-on-pilot) · [5. Link a PC](#5-link-a-pc-or-server)

**Use it:** [Commands](#what-you-can-say) · [Notifications](#hear-and-answer-messages) · [Camera](#camera) · [Routines](#routines) · [Teach](#teach-vision-a-task) · [Voice](#voice-language-chats)

**Help:** [What leaves your phone](#what-leaves-your-phone) · [Update](#update-and-remove) · [Fix a problem](#fix-a-problem)

<img src="screenshots/en/android-home.png" alt="Vision on Android" width="260"> <img src="screenshots/en/android-chat.png" alt="Conversation" width="260"> <img src="screenshots/en/android-setup.png" alt="Setup" width="260">

## What you need

- A phone with Android 8 or newer, 64-bit (almost every phone since 2017).
- About 5 minutes and a free AI key – or your PC/server running Vision.
- Internet – unless you download Gemma to the phone.

Vision for Android is a **test version** and isn't in the Play Store.

## 1. Install

1. On your phone, open the [releases page](https://github.com/schmavis777-hue/Project-Vision/releases) and pick the newest **Vision for Android**.
2. Under **Assets**, tap the file ending in `arm64.apk` (about 30 MB).
3. Open the downloaded file. Android asks whether your browser may install apps: allow it, go back, tap **Install**.
4. Open **Vision**.

**Samsung blocks it?** Settings → Security and privacy → switch **Auto Blocker** off, install, switch it on again.
**Play Protect warns?** Tap **More details → Install anyway**. The test version isn't registered with Google.

| Permission | What for | When |
|---|---|---|
| Install apps (for your browser) | Installing the downloaded file | Once, step 1 |
| Microphone | Talking to Vision | First tap on the core |
| Camera | Asking about what you see; the PC's QR code | First time you open the camera |
| Notifications | Showing reminders | First reminder |
| Notification access | "Read my messages", replying | Only if you want it |
| Accessibility **Vision Pilot** | Reading the screen and tapping in other apps | Only if you want Pilot |

## 2. How should Vision think?

Vision asks on first start. You can add the others later under **Settings** – set up two if you can.

| Choice | Good for | What you need |
|---|---|---|
| **AI key (free)** | Most people | A free account at Groq, Google, NVIDIA or OpenRouter |
| **On this phone** | Privacy, offline | 2.5 GB on Wi-Fi, best with 6 GB of memory or more |
| **Link PC or server** | You already run Vision on a PC or the laptop server | See [step 5](#5-link-a-pc-or-server) |

**Free key:** tap **AI key** → a service → **Open** and sign in → create a key, any name, copy it → back in Vision tap **Paste my key**. Vision tries it before saving.

| Service | Button for a new key | Good to know |
|---|---|---|
| Groq | **Create API Key** | Very fast, no card |
| Google Gemini | **Create API key** | Good with photos. On the free plan Google may use what you send |
| NVIDIA | **Generate API Key** | Nemotron 3.5 Lightning (like OpenUltron) |
| OpenRouter | **Create Key** | Many free models |

Claude and OpenAI work too but cost money – only after **Allow paid AIs** and the cost warning.

**Gemma on the phone:** **On this phone → Download (2.5 GB, on Wi-Fi).** It answers when there's no internet or key – or always with **Always use Gemma first**. Private, but slower and uses more battery.

## 3. Say something

Tap the core (or the mic at the bottom) and say "Set a timer for 10 minutes", "Turn on the flashlight", "Will it rain tomorrow?". You can also type. Tap the core while Vision speaks to interrupt.

**Conversation mode:** long-press the core – Vision listens again after every answer, like a phone call. **Say "Vision":** Settings → Voice and language. **Assistant button:** Settings → **Set as default assistant**.

## 4. Switch on Pilot

Pilot taps, types and scrolls in other apps for you ("Pilot: open Spotify and play my Chill playlist"). Optional.

1. **Switch:** crosshair at the bottom → **Open accessibility** → *Installed* or *Downloaded apps* → **Vision Pilot** → on → **Allow**.
2. **"Restricted setting" or grey switch:** **Vision app info** → three dots at the top right → **Allow restricted settings** (newer Samsungs: at the bottom of the page) → confirm → do part 1 again.
3. **Go:** "Pilot: open Clock and set an alarm for 7" – or just ask; Vision uses Pilot itself when needed.

Pilot asks before it sends, buys, deletes, installs or confirms. It never types into password fields, hides card numbers and codes, and stays out of banking, payment and password apps. **STOP** at the top ends it at once; it switches off after 5 quiet minutes and when the phone locks. Switch turns itself off? Set Vision's battery setting to **Unrestricted**.

## 5. Link a PC or server

Optional. Linked, the phone thinks with Vision on your PC or laptop server: same AI, tools, **jobs**, mail, calendar. When the PC is off, the phone carries on by itself.

1. Vision runs on the PC/server with phone access on (HUD → phone icon, or `vision phone`).
2. On the go: [Tailscale](https://tailscale.com/download) on PC and phone with the same account. At home the same Wi-Fi is enough.
3. On the PC's phone page find **🤖 Link the Android app**.
4. In the app: Settings → **Your PC / server** → **Scan the QR code** → Yes.

The code holds the address, access key and the fingerprint of the PC's certificate – the app trusts exactly this PC. The PC's **free** AI keys are copied to the phone (never mail, Telegram or phone secrets; paid keys only if you allow paid AIs). Turn off on the PC: `VISION_PHONE_SHARE_KEYS=0`.

Phone commands (alarm, flashlight, messages …) always stay on the phone. Say **"… on my PC"** to do something on the PC. Lost the phone? On the PC's phone page: **Create a new QR code**, then make new AI keys.

## What you can say

**Instant, no AI, no internet:** "Open WhatsApp", "Wake me at 6:30", "Timer 10 minutes", "Remind me to call Mom at 5 pm", "Pause", "Next song", "Volume 40", "Turn on the flashlight", "What's my battery?", "Open Wi-Fi settings", "Call 98765 43210" (you press call), "Read my notifications", "Reply to Ravi that I'm on my way", "Weather tomorrow in London", "Morning brief for Pune", "New chat".

**With an AI:** everything else – "Who won yesterday?", "Explain …", "Remember that I park on level 3", "Text Lea that …" (Vision prepares it, you send).

## Hear and answer messages

"Read my notifications" (the first time Android's page opens: switch **Vision** on), "Any messages from Ravi?", "Reply to Ravi that I'm on my way" – Vision repeats it and sends only after **"Yes"** or **Send it**. The question expires after a minute. Login codes are never read aloud; banking and password apps are left out; nothing is stored or sent to an AI.

## Camera

Camera button at the bottom left → point → tap **What is this?**, **Translate this**, **Read this out** … or shoot and ask. Google Gemini or Gemma can see pictures.

## Routines

"When I say movie time, volume 40, turn off the flashlight and open Netflix" – later just "Movie time". "When I get home, …" runs on "I'm home" (also leaving, work, car, "good night", "good morning"). "What are my routines?", "Delete the movie time routine". Opening an app runs last.

## Teach Vision a task

"Let me teach you to turn on dark theme" → do it once, slowly → **DONE** at the top → from now on "Turn on dark theme" (no AI needed, needs Pilot). "What have I taught you?" lists them. Never learns passwords, codes or card numbers.

## Voice, language, chats

Settings → Voice and language (English, German or like the phone, speed, voice). Spoken questions are always answered aloud; typed ones only with **Read answers aloud**. Chats: menu at the top left. Settings → Conversation for name, town and short/detailed answers.

## What leaves your phone

Your question goes only to the AI answering, or to your linked PC (Gemma: nothing leaves). Searches go to DuckDuckGo/Wikipedia, news to Google News, your town to Open-Meteo. Pilot sends the screen text to your AI with card numbers and codes hidden. Notifications are read by the phone only when you ask. Speech is turned into text by your phone's speech service. Keys are encrypted with the Android Keystore, kept out of backups.

## Update and remove

Settings → **Check for updates** → **Install** (Android asks). Settings and keys stay. Uninstall like any app – keys, chats, routines and lessons are deleted.

## Fix a problem

| Problem | Try this |
|---|---|
| "App not installed" | Make sure it's the `arm64.apk` and there's free space. Uninstall an older test version first. |
| Vision doesn't hear you | Allow the microphone. No speech service? Install Google's "Speech Recognition & Synthesis". |
| Key not accepted | Make a new key and copy all of it. |
| AI busy or limit reached | Wait a moment, or add a second free key. |
| Gemma stays at 0 % | Set your Wi-Fi to **Unmetered** in Android's settings. |
| Pilot switch grey | Part 2 of [step 4](#4-switch-on-pilot). |
| "Your PC isn't answering" | PC on, Vision running, phone access on, same Wi-Fi or Tailscale on both. |

Vision for Android rebuilds the Android test version of [OpenUltron](https://github.com/codeWithNitish01/OpenUltron) (Apache-2.0) without Rust/Tauri, with Vision's brain, certificate-pinned PC/server linking, weather and briefing without keys, conversation mode and more free AIs.
