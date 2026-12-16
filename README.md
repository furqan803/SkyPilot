<h1 align="center">SkyPilot for Windows</h1>

<p align="center">
  <b>Skydive-style realtime voice, live-video, and multi-task desktop copilot for Windows — bring your own Gemini, OpenAI, or Custom model.</b>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Windows-10%20%2F%2011-0078D6?logo=windows" alt="Windows 10/11">
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/License-MIT-22c55e" alt="License: MIT">
  <img src="https://img.shields.io/badge/Tests-8%2F8%20Passing-22c55e" alt="Tests Passing">
</p>

<p align="center">
  <img src="assets/skypilot-demo.gif" alt="SkyPilot Windows Realtime Working Demo" width="840">
</p>

---

## What is SkyPilot?

**SkyPilot** brings the **Skydive-style realtime desktop agent experience to Windows** — streaming your **live desktop video** and **live microphone audio** straight into a realtime multimodal model (such as **Gemini 4 Live** or **OpenAI Realtime**) over a persistent WebSocket, instead of slow screenshot-then-transcribe loops.

Talk naturally or type in the same live session, watch your real cursor glide smoothly across the screen, draw on-screen annotations, juggle multiple apps simultaneously with persistent task memory, and stay safe with an inline confirmation gate before sensitive actions.

---

## Key Features

- **Realtime Voice + Live Desktop Video Streaming** — Continuous `~1 fps` change-gated desktop stream + `16 kHz` raw microphone PCM over WebSocket (zero separate transcription delay) with live spoken replies (`Voice ON/OFF`).
- **Smooth Visible Cursor, Click Ripples & Realtime Typing** — Watch your real mouse glide smoothly to every target (`Speed: Fast / Normal / Slow`), flash a glowing cyan click ripple, and type character-by-character in real time.
- **Reliable Windows Scrolling & Drawing** — Multi-tick Win32 wheel scrolling (`scroll down 6`, `scroll up 6`, horizontal & vertical) and smooth `drag` support for Paint, PowerPoint, timelines, and sliders.
- **Multi-Task Memory & Instant Window Switching** — Juggle **CapCut + Chrome/YouTube + PowerPoint** at the same time. SkyPilot saves your progress per app in `tasks.json`, focuses existing windows via Win32 `SetForegroundWindow` (never launching duplicates), and resumes right where you left off.
- **Transparent Click-Through Screen Overlay** — Ask SkyPilot to *"circle the search bar"* or *"point to where I should click"* to draw glowing circles, arrows, step badges, labels, and answer cards directly on top of your Windows desktop.
- **Sensitive Action Confirmation Gate** — Automatically pauses before payments, purchases, checkout, deletes, sending emails/messages, logins/passwords, or `Alt+F4` and slides open an **Allow / Deny** bar.
- **Bring Your Own Model (Paid API or Custom)** — Works out of the box with Google Gemini (`gemini-4-live` + `gemini-3.1-flash-lite` / `gemini-3.5-flash` / `gemini-3.1-pro-preview`), OpenAI Realtime, or **any custom OpenAI-compatible model** (OpenRouter, Groq, Ollama, LM Studio, vLLM, LiteLLM) via one config file.

---

## Visual Walkthrough

### 1. Transparent Click-Through Screen Annotations & Realtime Acting
<p align="center">
  <img src="assets/overlay-demo.png" alt="SkyPilot Transparent Overlay Demo" width="820">
</p>

### 2. Persistent Multi-Task Memory Drawer
Switch between CapCut, Chrome, YouTube, PowerPoint, and more without losing context — click **Tasks** on the floating HUD or just say *"go back to CapCut and continue my video"*.
<p align="center">
  <img src="assets/hud-tasks.png" alt="SkyPilot Multi-Task Memory Drawer" width="820">
</p>

### 3. Sensitive Action Confirmation Gate
High-risk actions (checkout, payments, deletes, sending, logins, closing unsaved work) pause automatically until you click **Allow** or **Deny**.
<p align="center">
  <img src="assets/hud-safety.png" alt="SkyPilot Sensitive Action Safety Gate" width="820">
</p>

---

## How It Works (Architecture)

```mermaid
flowchart LR
    MIC["Live Mic (16 kHz PCM)"] --> WS["Realtime WebSocket<br/>(Gemini 4 Live / OpenAI Realtime)"]
    SCR["Live Desktop Feed (~1 fps MSS)"] --> WS
    TXT["Inline Text Input"] --> WS

    WS -->|"Spoken Audio (24 kHz)"| SPK["Speakers + HUD Subtitles"]
    WS -->|"act / find / draw"| GND["Visual UI Grounder<br/>(Gemini / Custom Vision Model)"]
    WS -->|"switch_window / list_windows"| WIN["Win32 Window Manager<br/>(EnumWindows + SetForegroundWindow)"]
    WS -->|"task start / update / switch"| MEM["Persistent Task Memory<br/>(tasks.json + HUD Drawer)"]

    GND --> SAFE{"Sensitive Action<br/>Safety Gate"}
    SAFE -->|"Sensitive"| CONF["Allow / Deny HUD Bar"]
    CONF -->|"Allow"| INP["Smooth Win32 SendInput<br/>(Move, Click, Scroll, Drag, Type)"]
    SAFE -->|"Safe"| INP
    GND --> OVL["Click-Through Screen Overlay<br/>(Circles, Arrows, Labels, Ripples)"]
```

---

## Quick Start (Windows 10 / 11 — 2 Minutes)

### Prerequisites
- **Windows 10 or 11 (x64)**
- **Python 3.11+** (or install the [Freefall v0.2.0 Windows MSI](https://github.com/walidboulanouar/freefall/releases), which bundles Python 3.12 + Freefall automatically)
- A **Google Gemini API key** (for `gemini-4-live`) or an OpenAI / Custom OpenAI-compatible API key

### 1. Clone & run one-command setup
```powershell
git clone https://github.com/YOUR_USERNAME/SkyPilot.git
cd SkyPilot
.\setup.ps1
```
`setup.ps1` installs `sounddevice` (and Freefall into `.venv` if the Freefall MSI isn't installed) and creates your local gitignored `model-config.ps1`.

### 2. Add your API key
Open `model-config.ps1` and paste your key:
```powershell
$APP_NAME       = "SkyPilot"
$GEMINI_API_KEY = "YOUR_GEMINI_API_KEY"
$LIVE_MODEL     = "gemini-live:gemini-4-live"
$GROUNDER_MODEL = "gemini:gemini-3.1-flash-lite"
```

### 3. Test your model connection
```powershell
.\skypilot.ps1 test
```

### 4. Launch SkyPilot
```powershell
.\skypilot.ps1
```
The floating **SkyPilot** glass bar appears at the top-center of your screen — just speak naturally!

---

## Using a Custom Model (Base URL + API Key + Model Name)

Want to plug in a higher-tier vision model (e.g., **OpenRouter**, **Claude**, **GPT**, **DeepSeek**, **Ollama**, **LM Studio**, or **vLLM**) for UI grounding or CLI tasks?

1. Open `model-config.ps1` and configure your custom endpoint:
   ```powershell
   $ACTIVE_PROFILE  = "custom"
   $GROUNDER_MODEL  = "custom"   # uses your custom model for visual clicking!

   $CUSTOM_BASE_URL = "https://openrouter.ai/api/v1"   # any /v1 OpenAI-compatible URL
   $CUSTOM_API_KEY  = "sk-or-your-key"
   $CUSTOM_MODEL    = "anthropic/claude-sonnet-4"
   ```
   *(For non-HTTPS `http://` on another LAN machine, set `$ALLOW_CLEARTEXT_HTTP = "1"`. Not needed for `https://` or `http://localhost`.)*
2. Test it:
   ```powershell
   .\skypilot.ps1 test
   ```
3. Launch SkyPilot:
   ```powershell
   .\skypilot.ps1
   ```

---

## Controls & Commands

| Control | Action |
|---|---|
| **Just speak** (green dot) | SkyPilot watches your screen and acts immediately |
| **`Ctrl + Space`** or **Mic ON/OFF** | Mute / unmute microphone from any app |
| **Voice ON/OFF** | Toggle spoken voice replies |
| **Speed: Fast / Normal / Slow** | Adjust visible mouse glide & realtime typing speed |
| **Tasks (N)** | Open the persistent multi-task memory drawer & switch apps |
| **Type** | Send a text command into the same live session |
| **Stop** | Cancel active actions, release keys, and clear screen drawings |

### Example Voice Workflows
- *"Open Chrome, go to YouTube, and search for lofi beats, then scroll down."*
- *"Circle the Windows Start button and label it Step 1."*
- *"Open Paint, select the rectangle tool, and drag a box in the middle of the canvas."*
- *"Start making a video in CapCut... okay while that exports, switch to Chrome and open YouTube... now go back to CapCut and continue where we left off."*

---

## Verified Working Tests

Run the automated test suite anytime:
```powershell
.\skypilot.ps1 check
```

Latest verified test output (`Windows 11 x64`, `Python 3.12`):
```text
Running SkyPilot automated test suite...
test_allows_safe_actions (test_skypilot.TestSafetyAndNormalization) ... ok
test_detects_sensitive_targets (test_skypilot.TestSafetyAndNormalization) ... ok
test_frame_to_screen_scaling (test_skypilot.TestSafetyAndNormalization) ... ok
test_normalizes_missing_at_prefix (test_skypilot.TestSafetyAndNormalization) ... ok
test_normalizes_scroll_shorthand (test_skypilot.TestSafetyAndNormalization) ... ok
test_multitask_switch_and_persistence (test_skypilot.TestTaskMemory) ... ok
test_app_aliases_and_speed_profiles (test_skypilot.TestWindowsControl) ... ok
test_enum_visible_windows_returns_list (test_skypilot.TestWindowsControl) ... ok

----------------------------------------------------------------------
Ran 8 tests in 0.018s

OK
```

### Live End-to-End Verification Log (Windows 11 + Gemini 4 Live)
- **WebSocket Realtime Stream:** `gemini-live:gemini-4-live` connected (`audio_out` + `transcript_out` streaming `< 1s`).
- **Visual UI Grounding:** `gemini:gemini-3.1-flash-lite` accurately resolved screen UI coordinates (`1280x720` → `1920x1080`).
- **Live Actions Verified:** `open "Chrome"`, `open "Paint"`, `open "https://..."`, smooth visible cursor `click`, realtime `type`, multi-tick `scroll`, smooth `drag`, `switch_window`, transparent `ScreenOverlay`, and sensitive-action `confirm` gate.

---

## Project Structure

```text
SkyPilot/
├── skypilot/
│   ├── __init__.py          # Package version
│   ├── __main__.py          # `python -m skypilot` entrypoint
│   ├── app.py               # Floating glass HUD, realtime WebSocket loop, tool router
│   ├── overlay.py           # Full-screen transparent click-through Windows overlay
│   ├── windows_control.py   # Win32 EnumWindows, SetForegroundWindow, speed profiles
│   ├── memory.py            # Persistent multi-task memory (tasks.json)
│   └── safety.py            # Sensitive action classifier, command normalization, scaling
├── tests/
│   └── test_skypilot.py     # Automated unit test suite
├── assets/
│   ├── skypilot-demo.gif    # Animated working demo
│   ├── overlay-demo.png     # Transparent overlay screenshot
│   ├── hud-tasks.png        # Multi-task memory drawer screenshot
│   └── hud-safety.png       # Sensitive action confirmation screenshot
├── config.example.ps1       # Safe config template (copy -> model-config.ps1)
├── config.example.toml      # Example Freefall config
├── setup.ps1                # One-command Windows installer
├── skypilot.ps1             # Launcher (`start`, `test`, `check`, `live`)
├── pyproject.toml
├── requirements.txt
└── LICENSE
```

---

## Security & Privacy

- `model-config.ps1`, `.env`, `tasks.json`, and `*.log` are strictly ignored in `.gitignore` — **API keys are never committed**.
- Screen frames and audio are streamed directly to the provider you configure; nothing is stored on disk unless you enable logs.
- Sensitive actions pause for explicit **Allow / Deny** confirmation when `$SAFE_CONFIRM = "1"`.

## Credits & License

Licensed under the [MIT License](LICENSE). Built on top of the open-source [Freefall](https://github.com/walidboulanouar/freefall) engine.
