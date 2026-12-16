<#
.SYNOPSIS
  One-command Windows setup for SkyPilot.
  - Detects Freefall MSI bundled Python OR creates a local .venv (Python 3.12+)
  - Installs sounddevice (microphone/speaker) and Freefall if needed
  - Creates your local model-config.ps1 from config.example.ps1 (gitignored)
#>

$ErrorActionPreference = "Stop"
$RepoDir = $PSScriptRoot

Write-Host "=== SkyPilot Windows Setup ===" -ForegroundColor Cyan

$FreefallPython = "C:\Program Files\Freefall\brain\python\python.exe"
$LocalVenvPython = Join-Path $RepoDir ".venv\Scripts\python.exe"
$PyLibsDir = Join-Path $RepoDir "pylibs"

if (Test-Path $FreefallPython) {
    Write-Host "[OK] Found Freefall bundled Python: $FreefallPython" -ForegroundColor Green
    New-Item -ItemType Directory -Force -Path $PyLibsDir | Out-Null
    Write-Host "Installing sounddevice into $PyLibsDir ..." -ForegroundColor Yellow
    & $FreefallPython -m pip install --quiet --target $PyLibsDir "sounddevice==0.5.6"
}
else {
    Write-Host "Freefall MSI not found in Program Files; setting up local .venv ..." -ForegroundColor Yellow
    if (-not (Test-Path $LocalVenvPython)) {
        if (Get-Command uv -ErrorAction SilentlyContinue) {
            uv venv --python 3.12 (Join-Path $RepoDir ".venv")
        } else {
            python -m venv (Join-Path $RepoDir ".venv")
        }
    }
    Write-Host "Installing Freefall + sounddevice into .venv ..." -ForegroundColor Yellow
    & $LocalVenvPython -m pip install --upgrade pip --quiet
    & $LocalVenvPython -m pip install "git+https://github.com/walidboulanouar/freefall.git" "sounddevice==0.5.6"
}

$ConfigPath = Join-Path $RepoDir "model-config.ps1"
$ExamplePath = Join-Path $RepoDir "config.example.ps1"
if (-not (Test-Path $ConfigPath)) {
    Copy-Item $ExamplePath $ConfigPath
    Write-Host "[CREATED] $ConfigPath — open it and paste your GEMINI_API_KEY (or custom model credentials)." -ForegroundColor Green
} else {
    Write-Host "[OK] Existing $ConfigPath preserved." -ForegroundColor Green
}

Write-Host "`nSetup complete! Next steps:" -ForegroundColor Cyan
Write-Host "  1. Edit model-config.ps1 with your API key"
Write-Host "  2. Test your model:   .\skypilot.ps1 test"
Write-Host "  3. Launch SkyPilot:   .\skypilot.ps1"
