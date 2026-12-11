@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_remote_mcp_devtunnel.ps1" %*
if errorlevel 1 (
  echo.
  echo [!] Launcher exited with error code %ERRORLEVEL%.
  pause
)
