<#
.SYNOPSIS
  SkyPilot Windows Launcher.
  Usage:
    .\skypilot.ps1              # Launch SkyPilot Realtime floating HUD
    .\skypilot.ps1 test         # Test your configured Gemini or Custom API key + model
    .\skypilot.ps1 check        # Run unit tests
    .\skypilot.ps1 live "task"  # One-shot terminal live task
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet("start", "update", "test", "check", "live", "help")]
    [string]$Action = "start",

    [Parameter(Position = 1)]
    [string]$Text = "",

    [switch]$NoConfirm
)

$ErrorActionPreference = "Stop"
$RepoDir = $PSScriptRoot

# Locate Python runtime (Freefall MSI bundled Python or local .venv)
$FreefallPython = "C:\Program Files\Freefall\brain\python\python.exe"
$LocalVenvPython = Join-Path $RepoDir ".venv\Scripts\python.exe"

if (Test-Path $FreefallPython) {
    $PythonExe = $FreefallPython
} elseif (Test-Path $LocalVenvPython) {
    $PythonExe = $LocalVenvPython
} else {
    Write-Error "No Python runtime found. Run .\setup.ps1 first."
    exit 1
}

# Build PYTHONPATH (repo root + local pylibs + user pylibs)
$paths = @($RepoDir)
foreach ($p in @((Join-Path $RepoDir "pylibs"), (Join-Path $env:USERPROFILE ".config\freefall\pylibs"))) {
    if (Test-Path $p) { $paths += $p }
}
if ($env:PYTHONPATH) { $paths += $env:PYTHONPATH }
$env:PYTHONPATH = ($paths -join ";")

# Load configuration (repo model-config.ps1, fallback to ~/.config/freefall/model-config.ps1)
$ConfigFile = Join-Path $RepoDir "model-config.ps1"
if (-not (Test-Path $ConfigFile)) {
    $UserConfig = Join-Path $env:USERPROFILE ".config\freefall\model-config.ps1"
    if (Test-Path $UserConfig) { $ConfigFile = $UserConfig }
}
if ($Action -ne "check" -and $Action -ne "help" -and $Action -ne "start" -and $Action -ne "update") {
    if (-not (Test-Path $ConfigFile)) {
        Write-Error "Missing model-config.ps1. Run .\setup.ps1 first or launch SkyPilot GUI to configure your API key."
        exit 1
    }
    . $ConfigFile
} elseif ($Action -eq "start" -and (Test-Path $ConfigFile)) {
    . $ConfigFile
}

# Export API keys & specs
if ($GEMINI_API_KEY -and $GEMINI_API_KEY -ne "YOUR_GEMINI_API_KEY") { $env:GEMINI_API_KEY = $GEMINI_API_KEY }
if ($OPENAI_API_KEY) { $env:OPENAI_API_KEY = $OPENAI_API_KEY }
if ($ACTIVE_PROFILE -eq "custom" -or $GROUNDER_MODEL -eq "custom") {
    $env:FREEFALL_OPENAI_COMPATIBLE_BASE_URL = $CUSTOM_BASE_URL.TrimEnd("/")
    $env:OPENAI_COMPATIBLE_API_KEY = $CUSTOM_API_KEY
    if ($ALLOW_CLEARTEXT_HTTP -eq "1") { $env:FREEFALL_ALLOW_CLEARTEXT_BASE_URL = "1" }
}

switch ($Action) {
    "start" {
        if (-not $APP_NAME) { $APP_NAME = "SkyPilot" }
        if (-not $LIVE_MODEL) { $LIVE_MODEL = "gemini-live:gemini-4-live" }
        $GrounderSpec = if ($GROUNDER_MODEL -eq "custom") { "openai-compatible:$CUSTOM_MODEL" } elseif ($GROUNDER_MODEL) { $GROUNDER_MODEL } else { "gemini:gemini-3.1-flash-lite" }

        $env:SKYPILOT_NAME         = $APP_NAME
        $env:SKYPILOT_SPEED        = if ($MOUSE_SPEED) { $MOUSE_SPEED } else { "normal" }
        $env:SKYPILOT_CONFIRM      = if ($SAFE_CONFIRM) { $SAFE_CONFIRM } else { "1" }
        $env:FREEFALL_HUD_LIVE     = $LIVE_MODEL
        $env:FREEFALL_HUD_GROUNDER = $GrounderSpec

        Write-Host "Launching $APP_NAME ($LIVE_MODEL + grounder=$GrounderSpec, speed=$($env:SKYPILOT_SPEED))..." -ForegroundColor Cyan
        Start-Process -FilePath $PythonExe -ArgumentList "-B", "-m", "skypilot" -WindowStyle Hidden
    }
    "update" {
        Write-Host "Stopping running SkyPilot (if any) and pulling latest update from GitHub..." -ForegroundColor Cyan
        Get-Process python -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -in @("SkyPilot", "Freefall Skydive") } | Stop-Process -Force -ErrorAction SilentlyContinue
        & $PythonExe -B -m skypilot.updater
    }
    "test" {
        $Spec = if ($ACTIVE_PROFILE -eq "custom") { "openai-compatible:$CUSTOM_MODEL" } else { "gemini:$GEMINI_MODEL" }
        Write-Host "Testing model connectivity: $Spec" -ForegroundColor Cyan
        & $PythonExe -B -m freefall.cli doctor --ping --ping-spec $Spec
    }
    "check" {
        Write-Host "Running SkyPilot automated test suite..." -ForegroundColor Cyan
        & $PythonExe -B -m unittest discover -s (Join-Path $RepoDir "tests") -v
    }
    "live" {
        if (-not $Text) {
            Write-Error 'Provide a task, e.g. .\skypilot.ps1 live "open Notepad" -NoConfirm'
            exit 1
        }
        $Spec = if ($ACTIVE_PROFILE -eq "custom") { "openai-compatible:$CUSTOM_MODEL" } else { "gemini:$GEMINI_MODEL" }
        $argsList = @("-B", "-m", "freefall.cli", "run", "--provider", $Spec, "--decider", $DECIDER, "--live", "--yes-live", "--text", $Text)
        if ($NoConfirm) { $argsList += "--no-confirm" }
        & $PythonExe @argsList
    }
    default {
        Write-Host @"
SkyPilot Windows Launcher

  .\setup.ps1                 First-time setup (creates model-config.ps1)
  .\skypilot.ps1              Launch SkyPilot floating realtime HUD
  .\skypilot.ps1 test         Ping & verify your Gemini or Custom model
  .\skypilot.ps1 check        Run the automated unit test suite
  .\skypilot.ps1 live "task"  Run a single live task from terminal
"@
    }
}
