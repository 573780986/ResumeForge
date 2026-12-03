@echo off
rem One-click updater: build frontend + sync backend/frontend sources into the
rem local exe install (resources/payload). It backs up old files first; just
rem reopen ResumeForge.exe afterwards. Run by double-click.
setlocal
set "SCRIPT=%~dp0scripts\update-local-exe.ps1"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT%" %*
if errorlevel 1 (
  echo.
  echo Update failed. See the error above.
  pause
  exit /b 1
)
echo.
pause
