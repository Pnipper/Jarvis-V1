@echo off
title Jarvis shortcut
cd /d "%~dp0"
rem Puts a "Jarvis V1" shortcut with the JV-1 logo on your desktop.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$d=[Environment]::GetFolderPath('Desktop'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut($d+'\Jarvis V1.lnk'); $s.TargetPath='%~dp0Start Jarvis.bat'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0jarvis.ico,0'; $s.Description='Jarvis V1 voice assistant'; $s.WindowStyle=7; $s.Save()"
if errorlevel 1 (
  echo Could not create the shortcut.
) else (
  echo Done. A "Jarvis V1" shortcut with its logo is on your desktop.
)
pause
