@echo off
setlocal EnableExtensions

set "SCRIPT_DIR=%~dp0"
for %%I in ("%SCRIPT_DIR%..\..") do set "DEVKIT_DIR=%%~fI"
set "ENGINE_SCRIPT=%DEVKIT_DIR%\engine\dev_turbo_mcp.py"

set "PYTHONUNBUFFERED=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONUTF8=1"
if not defined NODE_OPTIONS set "NODE_OPTIONS=--max-old-space-size=8192"

REM Fast-path (<10ms, zero probe) when DEVKIT_PYTHON was pre-verified at build/install time
if defined DEVKIT_PYTHON (
  if exist "%DEVKIT_PYTHON%" (
    "%DEVKIT_PYTHON%" "%ENGINE_SCRIPT%" %*
    exit /b %ERRORLEVEL%
  )
)

REM Fallback discovery when launched manually without DEVKIT_PYTHON
set "PICKED_PY="
if defined DEVKIT_REPO_DIR (
  if exist "%DEVKIT_REPO_DIR%\.venv\Scripts\python.exe" set "PICKED_PY=%DEVKIT_REPO_DIR%\.venv\Scripts\python.exe"
  if not defined PICKED_PY if exist "%DEVKIT_REPO_DIR%\backend\.venv\Scripts\python.exe" set "PICKED_PY=%DEVKIT_REPO_DIR%\backend\.venv\Scripts\python.exe"
)
if not defined PICKED_PY if exist "%DEVKIT_DIR%\windows\.venv\Scripts\python.exe" set "PICKED_PY=%DEVKIT_DIR%\windows\.venv\Scripts\python.exe"
if not defined PICKED_PY if exist "%DEVKIT_DIR%\.venv\Scripts\python.exe" set "PICKED_PY=%DEVKIT_DIR%\.venv\Scripts\python.exe"

if defined PICKED_PY (
  "%PICKED_PY%" -c "import mcp" >nul 2>&1
  if not errorlevel 1 (
    "%PICKED_PY%" "%ENGINE_SCRIPT%" %*
    exit /b %ERRORLEVEL%
  )
)

where python >nul 2>&1
if not errorlevel 1 (
  python "%ENGINE_SCRIPT%" %*
  exit /b %ERRORLEVEL%
)

py -3 "%ENGINE_SCRIPT%" %*
exit /b %ERRORLEVEL%
