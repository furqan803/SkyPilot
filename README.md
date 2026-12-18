<h1 align="center">SkyPilot for Windows</h1>

<p align="center">
  <b> Skydive-style realtime voice, live-video, Windows-expert, and multi-task desktop copilot .</b>
</p>

<p align="center">
  <a href="https://github.com/furqan803/SkyPilot/archive/refs/tags/v1.2.0.zip">
    <img src="https://img.shields.io/badge/Download-SkyPilot%20v1.2.0%20for%20Windows%20(.zip)-16a34a?style=for-the-badge&logo=windows" alt="Download SkyPilot for Windows">
  </a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Windows-10%20%2F%2011-0078D6?logo=windows" alt="Windows 10/11">
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/License-MIT-22c55e" alt="License: MIT">
  <img src="https://img.shields.io/badge/Tests-18%2F18%20Passing-22c55e" alt="Tests Passing">
</p>

<p align="center">
  <img src="assets/skypilot-demo.gif" alt="SkyPilot Windows Realtime Working Demo" width="840">
</p>

---

## Download & Install in 3 Easy Steps (No Coding Required!)

Anyone can install and use **SkyPilot** like a regular Windows desktop app — **zero PowerShell or code editing needed**:

1. **Download SkyPilot:**
   - Click the green button above — or direct download link:
     👉 **[Download SkyPilot v1.2.0 for Windows (.zip)](https://github.com/furqan803/SkyPilot/archive/refs/tags/v1.2.0.zip)**
     *(or latest `main`: [SkyPilot-main.zip](https://github.com/furqan803/SkyPilot/archive/refs/heads/main.zip))*
   - Right-click the downloaded `.zip` file → **Extract All...**
2. **Double-click `Install-SkyPilot.bat`:**
   - Automatically installs dependencies if needed and creates a **SkyPilot** icon on your **Desktop** & **Start Menu**.
   - Launches SkyPilot with **no black terminal window**.
3. **Grant Access & Add Your API Key (No Coding!):**
   - On first open, the **SkyPilot Setup, Permissions & Settings** window opens automatically:
     - **Tab 4 (Access & Safety):** Review and grant Screen, Microphone, Mouse/Keyboard, Folder Organizer, and Safety Confirmation permissions (with live hardware checks and 1-click Windows Privacy links).
     - **Tab 1 (AI Providers):** Add your **Google Gemini**, **OpenAI**, or **OpenRouter** API key and click **Test**.
     - **Tab 2 (Custom API):** Or enter any **Custom Base URL + Model Name + API Key** (Ollama, LM Studio, vLLM, Groq, DeepSeek, LiteLLM) and click **Test Custom API**.
     - **Tab 3 (Speed & Cursor):** Choose **Fast / Normal / Slow** speed and **Shared Cursor** (keeps your mouse free while SkyPilot works!) or **Visible Glide**.
   - Click **Grant Access, Save & Start**!

After that, just **double-click the SkyPilot icon on your Desktop** anytime and start talking!

### How to Update Later (No Deleting or Re-Downloading Needed!)
Whenever a new update is pushed to GitHub, you **never** need to uninstall or delete SkyPilot:
- **Option 1 (Inside the App):** Click **`Settings`** on the floating bar → click **`Check Update`** (top-right) → click **`Install Update`**.
- **Option 2 (1-Click File):** Double-click **`Update-SkyPilot.bat`** inside your SkyPilot folder. It updates SkyPilot in-place (works for both `.zip` downloads and `git clone`) while **keeping all your saved API keys, Settings, and permissions intact**, then relaunches SkyPilot automatically!

---

## Why SkyPilot Feels Like OpenAI Skydive on Windows

Unlike slow screenshot-then-transcribe bots, **SkyPilot streams everything LIVE**:

- **True Realtime Live Audio + Live Video Stream** — Streams continuous desktop video + raw `16 kHz` mic audio straight into **Gemini 4 Live** (or OpenAI Realtime) over a persistent WebSocket, pushing fresh post-action frames immediately (`~150 ms`) and supporting **direct 0–1000 live-video coordinates** (zero extra lookup round-trip!).
- **Deep Windows 10/11 OS Mastery (`windows_feature`)** — Knows where every Windows setting, shortcut, and feature lives and executes them in **< 50 ms**:
  - **Settings pages:** Wi-Fi, Bluetooth, VPN, Display, Night Light, Dark Mode, Sound, Mic/Camera Privacy, Battery, Storage, Installed Apps, Startup Apps, Windows Update, Defender, Printers, About.
  - **Window & Desktop control:** Snap Left/Right, Maximize, Minimize, Show Desktop, Task View, Virtual Desktops (`new_desktop`, `next_desktop`), Task Manager, Snipping Tool, Clipboard History, Volume & Media controls.
  - **Instant keyboard mastery:** Chrome/Edge (`Ctrl+L`, `Ctrl+T`, `Ctrl+Shift+T`), File Explorer, PowerPoint, CapCut, Office shortcuts.
- **Autonomous Multi-Step Task Completion + Multi-Task Memory** — Registers multi-step checklists (`Open Chrome → Go to YouTube → Search → Play first video`) and finishes every step instead of stopping halfway. Juggle **CapCut + Chrome/YouTube + PowerPoint** simultaneously — SkyPilot remembers each app's exact progress in `tasks.json`, focuses already-open windows cleanly, and resumes right where you left off.
- **Smooth Visible Mouse, Click Ripples & Realtime Typing** — Watch your real mouse glide smoothly (`Speed: Fast / Normal / Slow`), flash glowing cyan click ripples, scroll smoothly across Chrome/CapCut/Explorer, drag shapes in Paint/PowerPoint, and type character-by-character live.
- **Animated On-Screen Drawing & Custom Text Colors** — Say *"write that in red"* or *"draw a scene of my life with a camera, YouTube icon, sun, and title 'A Life in Motion'"* to watch stroke-by-stroke vector art and custom-styled text render live on a transparent click-through Windows overlay!
- **1-Second Safe Folder Organizer (+ Full Undo)** — Say *"organize my Downloads folder"* or *"clean up my Desktop"* to sort loose files into `Images/`, `Videos/`, `Documents/`, `Installers/`, `Archives/`, `Code/` in under 1 second — nothing is ever deleted, and *"undo"* reverses every move!
- **Dynamic Wake-Word / Conversation Guard** — Recording a video or talking to someone nearby? Say *"I'm talking to the camera, only wake up when I call you Sparsh"* — SkyPilot switches to `Wake: Sparsh` mode and stays quiet until addressed by name.
- **Login Handoff & Hard Safety Guardrails** — Automatically pauses on login/OTP/CAPTCHA/banking pages with a **`Your turn — Resume`** banner. Hard-blocks entering bank passwords/PINs, money transfers, and bypassing CAPTCHAs; asks explicit **Allow / Deny** approval before payments, purchases, deletes, sending messages, or `Alt+F4`.
- **Dedicated Copyable Popup Window for Summaries & Scripts** — Whenever you ask for a **summary, video/presentation script, code, or notes**, SkyPilot opens a sleek dark-glass popup window with **Copy All**, **Save As...**, and **Pin ON/OFF** buttons.
- **Cooperative Cursor (Use Your Own Mouse Simultaneously!)** — Choose **Shared Cursor** (SkyPilot flashes a glowing ring at its click target and immediately returns your cursor so you keep working freely!) or **Visible Glide** (smooth cursor movement that immediately yields control the instant you touch your mouse).
- **Multi-Provider Settings with Live Testing (Gemini, OpenAI, OpenRouter & Custom API)** — Add and test **Google Gemini**, **OpenAI**, **OpenRouter**, or any **Custom OpenAI-Compatible API** (`Base URL + Model Name + API Key`) right inside the Settings GUI, switch Speed (`Fast / Normal / Slow`) & Cursor modes with auto-save, and hot-reload live without restarting!
- **First-Run Access & Permissions Consent Screen** — Transparently lets downloaded desktop users review and grant Screen, Microphone, OS Control, Folder Organizer, and Safety Confirmation access with live mic/display checks and 1-click Windows Privacy links.

---

## Visual Walkthrough

### 1. Transparent Click-Through Screen Annotations & Realtime Acting
<p align="center">
  <img src="assets/overlay-demo.png" alt="SkyPilot Transparent Overlay Demo" width="820">
</p>

### 2. Persistent Multi-Task Memory Drawer
<p align="center">
  <img src="assets/hud-tasks.png" alt="SkyPilot Multi-Task Memory Drawer" width="820">
</p>

### 3. Sensitive Action Confirmation Gate
<p align="center">
  <img src="assets/hud-safety.png" alt="SkyPilot Sensitive Action Safety Gate" width="820">
</p>

---

## How It Works (Architecture)

```mermaid
flowchart LR
    MIC["Live Mic (16 kHz PCM)"] --> WS["Realtime WebSocket<br/>(Gemini 4 Live / OpenAI Realtime)"]
    SCR["Live Desktop Stream (~1 fps + instant post-act push)"] --> WS
    TXT["Inline Text Input"] --> WS

    WS -->|"Spoken Audio (24 kHz)"| SPK["Speakers + Custom-Styled Overlay"]
    WS -->|"Direct 0-1000 Coords / Grounder"| SAFE{"Hard Guardrails +<br/>Allow/Deny Gate"}
    WS -->|"windows_feature"| WINOS["Windows 10/11 OS Engine<br/>(ms-settings:, Snap, Media, Shortcuts)"]
    WS -->|"switch_window / organize_folder"| WIN["Win32 Window & File Manager"]
    WS -->|"task checklist"| MEM["Multi-Task Memory (tasks.json)"]
    WS -->|"show_output"| POP["Dedicated Copyable Popup Window"]
    WS -->|"draw / draw_scene"| OVL["Click-Through Animated Overlay"]
    SAFE -->|"Approved"| INP["Smooth Win32 SendInput<br/>(Move, Click, Scroll, Drag, Type)"]
```

---

## Controls on the Floating Bar

| Control | What it does |
|---|---|
| **Just speak** (green dot) | SkyPilot watches your screen and acts in real time |
| **`Ctrl + Space`** or **Mic ON/OFF** | Mute / unmute microphone from any app |
| **Voice ON/OFF** | Toggle spoken voice replies |
| **Wake: Any / Name** | Shows active wake-word guard (click to reset to always-listening) |
| **Speed: Fast / Normal / Slow** | Switch & auto-save visible mouse glide & realtime typing speed |
| **Cursor: Shared / Follow** | Switch & auto-save Shared Cursor (keeps your mouse free!) vs Visible Glide (auto-yields on user move) |
| **Tasks (N)** | Open persistent multi-task checklist drawer & switch apps |
| **Type** | Type a command into the exact same live session |
| **Settings** | Open 4-tab Settings GUI (Gemini/OpenAI/OpenRouter/Custom API + Test, Speed & Cursor, Access Permissions) |
| **Stop** | Cancel active actions, release keys, and clear screen drawings |

---

## Try Saying These Commands

- *"Open Chrome, go to YouTube, search for lofi coding beats, and play the first video."*
- *"Turn on Dark Mode settings"* / *"Open Wi-Fi settings"* / *"Snap this window to the left."*
- *"My Downloads folder is messy — organize it for me."* *(and later: "Undo organizing Downloads")*
- *"Write 'Hello World' in red with a dark background."*
- *"Draw a scene titled 'A Life in Motion' with a stick figure, camera, YouTube icon, and sun."*
- *"I am talking to the camera right now — only wake up when I call you Sparsh."*
- *"Write a 30-second YouTube intro script"* → opens in the **dedicated copyable popup window**!
- *"Start editing in CapCut... while that exports, open Chrome and search Pinterest... now go back to CapCut and continue where we left off."*

---

## For Developers (CLI & Antigravity MCP Integration)

```powershell
git clone https://github.com/furqan803/SkyPilot.git
cd SkyPilot
.\setup.ps1
.\skypilot.ps1 check     # Run automated test suite (17/17 tests)
.\skypilot.ps1 test      # Ping your configured Gemini or Custom model
.\skypilot.ps1           # Launch SkyPilot floating HUD
```

**Antigravity MCP Server:** SkyPilot also ships a stdio MCP server (`python -m skypilot.mcp_server`) exposing `skypilot_launch_realtime_hud`, `skypilot_capture_screen`, `skypilot_navigate_os`, `skypilot_windows`, `skypilot_windows_feature`, `skypilot_tasks`, `skypilot_organize_folder`, and `skypilot_show_popup`.

---

## Verified Automated Test Results (`17/17 Passing`)

```text
Ran 17 tests in 1.809s — OK
- Sensitive action confirmation classifier & hard bank/CAPTCHA guardrails
- Windows 10/11 OS Mastery Settings URI & feature routing
- Direct-live coordinate scaling, missing-@ normalization & scroll shorthand
- Multi-step task checklist persistence & app-switching resume digest
- Safe folder organizer (Images/Videos/Documents/Installers/Code) + full Undo
- Animated overlay color resolution & dedicated summary/script popup styles
- GUI Setup/Settings key validation & MCP server tool registration
```

## Security & Privacy

- Your API keys are saved **only locally** on your PC (`%USERPROFILE%\.config\freefall\skypilot-settings.json` / gitignored `model-config.ps1`) and are never committed or shared.
- Hard guardrails block entering bank passwords/PINs, money transfers, and bypassing CAPTCHAs; sensitive actions require explicit **Allow / Deny** confirmation.

## Credits & License

Licensed under the [MIT License](LICENSE). Built on top of the open-source [Freefall](https://github.com/walidboulanouar/freefall) engine.
