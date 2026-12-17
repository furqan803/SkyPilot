<#
.SYNOPSIS
  One-command Windows setup for SkyPilot (used by Install-SkyPilot.bat and PowerShell users).
  - Detects Freefall MSI bundled Python OR creates a local .venv (Python 3.11+)
  - Installs sounddevice & Freefall automatically
  - Creates a Desktop & Start Menu shortcut so non-technical users can launch with a double-click
#>
param(
    [switch]$CreateShortcut,
    [switch]$LaunchAfter
)

$ErrorActionPreference = "Stop"
$RepoDir = $PSScriptRoot

Write-Host "=== SkyPilot Windows Setup ===" -ForegroundColor Cyan

$FreefallPython = "C:\Program Files\Freefall\brain\python\python.exe"
$LocalVenvPython = Join-Path $RepoDir ".venv\Scripts\python.exe"
$PyLibsDir = Join-Path $RepoDir "pylibs"

if (Test-Path $FreefallPython) {
    Write-Host "[OK] Found Freefall bundled Python: $FreefallPython" -ForegroundColor Green
    New-Item -ItemType Directory -Force -Path $PyLibsDir | Out-Null
    Write-Host "Installing microphone support (sounddevice)..." -ForegroundColor Yellow
    & $FreefallPython -m pip install --quiet --target $PyLibsDir "sounddevice==0.5.6"
}
else {
    Write-Host "Setting up standalone Python virtual environment (.venv)..." -ForegroundColor Yellow
    $hasPython = Get-Command python -ErrorAction SilentlyContinue
    if (-not $hasPython) {
        if (Get-Command winget -ErrorAction SilentlyContinue) {
            Write-Host "Python not found — installing Python 3.12 via winget..." -ForegroundColor Yellow
            winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
        } else {
            Write-Error "Python 3.11+ is required. Download it from https://www.python.org/downloads/ (check 'Add Python to PATH') and run Install-SkyPilot.bat again."
            exit 1
        }
    }
    if (-not (Test-Path $LocalVenvPython)) {
        if (Get-Command uv -ErrorAction SilentlyContinue) {
            uv venv --python 3.12 (Join-Path $RepoDir ".venv")
        } else {
            python -m venv (Join-Path $RepoDir ".venv")
        }
    }
    Write-Host "Installing Freefall + sounddevice into .venv (takes ~30 seconds)..." -ForegroundColor Yellow
    & $LocalVenvPython -m pip install --upgrade pip --quiet
    & $LocalVenvPython -m pip install --quiet "git+https://github.com/walidboulanouar/freefall.git" "sounddevice==0.5.6"
}

# Create Desktop & Start Menu shortcuts (no terminal window on launch!)
if ($CreateShortcut -or $true) {
    try {
        $WshShell = New-Object -ComObject WScript.Shell
        $VbsPath  = Join-Path $RepoDir "Launch-SkyPilot.vbs"
        $IconPath = Join-Path $RepoDir "assets\skypilot.ico"

        foreach ($linkDir in @(
            [Environment]::GetFolderPath("Desktop"),
            (Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs")
        )) {
            if (Test-Path $linkDir) {
                $lnkPath = Join-Path $linkDir "SkyPilot.lnk"
                $sc = $WshShell.CreateShortcut($lnkPath)
                $sc.TargetPath = "wscript.exe"
                $sc.Arguments  = "`"$VbsPath`""
                $sc.WorkingDirectory = $RepoDir
                $sc.Description = "SkyPilot Realtime Voice & Desktop Copilot"
                if (Test-Path $IconPath) { $sc.IconLocation = $IconPath }
                $sc.Save()
            }
        }
        Write-Host "[OK] Created Desktop & Start Menu shortcuts for SkyPilot!" -ForegroundColor Green
    } catch {
        Write-Warning "Could not create shortcut automatically: $_"
    }
}

Write-Host "`nSetup complete!" -ForegroundColor Cyan
Write-Host "  - Double-click the 'SkyPilot' icon on your Desktop (or Launch-SkyPilot.vbs) anytime."
Write-Host "  - On first open, paste your Gemini API key in the Settings window and click 'Save & Start SkyPilot'."

if ($LaunchAfter) {
    Write-Host "`nLaunching SkyPilot now..." -ForegroundColor Green
    Start-Process "wscript.exe" -ArgumentList "`"$(Join-Path $RepoDir 'Launch-SkyPilot.vbs')`""
}
