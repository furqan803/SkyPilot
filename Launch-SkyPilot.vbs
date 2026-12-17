' SkyPilot Silent Desktop Launcher (launches GUI with zero black terminal window)
Option Explicit
Dim fso, sh, repoDir, cmd
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh  = CreateObject("WScript.Shell")
repoDir = fso.GetParentFolderName(WScript.ScriptFullName)
cmd = "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File """ & repoDir & "\skypilot.ps1"" start"
sh.Run cmd, 0, False
