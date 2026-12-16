# ==============================================================================
# SkyPilot Configuration Template
# Copy this file to `model-config.ps1` (auto-created by setup.ps1) and add your key.
# `model-config.ps1` is listed in .gitignore so your API keys are never committed.
# ==============================================================================

# App display name shown in the floating HUD
$APP_NAME = "SkyPilot"

# Active profile for CLI / Planner / Grounder: "gemini" or "custom"
$ACTIVE_PROFILE = "gemini"

# --- Profile 1: Google Gemini (Recommended for Realtime Voice + Video) ---
$GEMINI_API_KEY = "YOUR_GEMINI_API_KEY"
$GEMINI_MODEL   = "gemini-3.1-flash-lite"

# Optional: OpenAI API key if using openai-realtime:gpt-realtime
$OPENAI_API_KEY = ""

# Real-time live audio+video streaming model:
#   "gemini-live:gemini-4-live"                 (flagship realtime, uses GEMINI_API_KEY)
#   "gemini-live:gemini-3.1-flash-live-preview" (lighter/cheaper, uses GEMINI_API_KEY)
#   "openai-realtime:gpt-realtime"              (uses OPENAI_API_KEY)
$LIVE_MODEL = "gemini-live:gemini-4-live"

# Visual UI Grounder (locates buttons/fields/icons on screen):
#   "gemini:gemini-3.1-flash-lite"   (fast, works on free-tier Gemini key)
#   "gemini:gemini-3.5-flash"        (higher intelligence - paid/available quota)
#   "gemini:gemini-3.1-pro-preview"  (highest reasoning - paid Gemini billing)
#   "custom"                         (uses your CUSTOM_BASE_URL + CUSTOM_API_KEY + CUSTOM_MODEL below)
$GROUNDER_MODEL = "gemini:gemini-3.1-flash-lite"

# --- Profile 2: Custom OpenAI-Compatible Model ---
# Works with OpenRouter, OpenAI, Anthropic proxy, Groq, Together, DeepSeek, Ollama, LM Studio, vLLM, LiteLLM.
# Tip: To use a frontier vision model (e.g. Claude / GPT / Gemini Pro via OpenRouter) for UI clicking,
# set $GROUNDER_MODEL = "custom" and fill in these 3 values:
$CUSTOM_BASE_URL = "https://api.example.com/v1"
$CUSTOM_API_KEY  = "YOUR_CUSTOM_API_KEY"
$CUSTOM_MODEL    = "your-model-name"

# Set to "1" ONLY if your custom base URL uses non-HTTPS http:// on another machine (LAN IP).
$ALLOW_CLEARTEXT_HTTP = "0"

# --- Behavior & Safety ---
$MOUSE_SPEED  = "normal"  # "fast" | "normal" | "slow" (visible cursor & realtime typing)
$SAFE_CONFIRM = "1"       # "1" = ask confirmation before sensitive actions (pay, delete, send, login, Alt+F4)

# Safety checker & non-live CLI Speech-to-Text
$DECIDER      = "local"
$STT_SPEC     = "gemini:gemini-3.1-flash-lite"
$STT_LANGUAGE = "en"
