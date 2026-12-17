@echo off
title SkyPilot — One-Click Windows Installer
color 0B
echo.
echo  ============================================================
echo    SkyPilot for Windows — One-Click Desktop App Installer
echo  ============================================================
echo.
echo  Setting up SkyPilot (no coding required)...
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" -CreateShortcut -LaunchAfter
if errorlevel 1 (
    echo.
    echo  Setup encountered an error. Please check the message above.
    pause
    exit /b 1
)
echo.
echo  All done! You can now launch SkyPilot anytime from your Desktop icon.
timeout /t 4 >nul
