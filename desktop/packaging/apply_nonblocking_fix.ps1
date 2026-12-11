$ErrorActionPreference = "Continue"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$VenvPython = Join-Path $RepoRoot "windows\.venv\Scripts\python.exe"

Write-Host "[1/3] 校验非阻塞后端与密钥兜底..." -ForegroundColor Cyan
& $VenvPython -m unittest (Join-Path $RepoRoot "windows\tests\test_desktop_tunnel.py") -v
if ($LASTEXITCODE -ne 0) { throw "单元测试失败" }

Write-Host "[2/3] 停止卡死的旧网桥并快速重新打包 devkit-bridge.exe..." -ForegroundColor Cyan
Get-Process devkit-desktop, devkit-bridge -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 600
$DistDir = Join-Path $RepoRoot "desktop\dist"
$WorkDir = Join-Path $RepoRoot "desktop\build\pyinstaller"
& $VenvPython -m PyInstaller --noconfirm --distpath $DistDir --workpath $WorkDir (Join-Path $PSScriptRoot "devkit_bridge.spec")
$BuiltExe = Join-Path $DistDir "devkit-bridge.exe"
Copy-Item -Force $BuiltExe (Join-Path $RepoRoot "desktop\src-tauri\binaries\devkit-bridge-x86_64-pc-windows-msvc.exe")
Copy-Item -Force $BuiltExe (Join-Path $DistDir "DevKit-Desktop-win64\devkit-bridge.exe")

Write-Host "[3/3] 启动新版桌面端并秒级自检 (3秒超时)..." -ForegroundColor Cyan
Start-Process (Join-Path $DistDir "DevKit-Desktop-win64\devkit-desktop.exe")
Start-Sleep -Seconds 4
& curl.exe --noproxy "*" --max-time 3 -sS http://127.0.0.1:8765/_desktop/api/tunnel/status
Write-Host ""
