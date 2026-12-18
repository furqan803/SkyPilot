@echo off
title SkyPilot — One-Click Updater
color 0B
echo.
echo  ============================================================
echo    SkyPilot — Checking GitHub for Latest Updates
echo  ============================================================
echo.
echo  Updating in-place (your API keys and Settings stay safe)...
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0skypilot.ps1" update
if errorlevel 1 (
    echo.
    echo  Update failed. Please check your internet connection and try again.
    pause
    exit /b 1
)
echo.
echo  Restarting SkyPilot with the latest version...
timeout /t 2 >nul
wscript.exe "%~dp0Launch-SkyPilot.vbs"
