$ErrorActionPreference = "Continue"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$VenvPython = Join-Path $RepoRoot "windows\.venv\Scripts\python.exe"

Write-Host "[1/5] 应用并校验隧道与登录逻辑..." -ForegroundColor Cyan
& $VenvPython (Join-Path $PSScriptRoot "patch_bridge_force_login.py")
& $VenvPython -m unittest (Join-Path $RepoRoot "windows\tests\test_desktop_tunnel.py") -v
if ($LASTEXITCODE -ne 0) {
    throw "单元测试未通过，已中止打包。"
}

Write-Host "[2/5] 停止旧进程并重新打包 devkit-bridge.exe..." -ForegroundColor Cyan
Get-Process devkit-desktop, devkit-bridge -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 600
$DistDir = Join-Path $RepoRoot "desktop\dist"
$WorkDir = Join-Path $RepoRoot "desktop\build\pyinstaller"
& $VenvPython -m PyInstaller --noconfirm --distpath $DistDir --workpath $WorkDir (Join-Path $PSScriptRoot "devkit_bridge.spec")
$BuiltExe = Join-Path $DistDir "devkit-bridge.exe"
if (-not (Test-Path $BuiltExe)) {
    throw "devkit-bridge.exe 打包失败。"
}
Copy-Item -Force $BuiltExe (Join-Path $RepoRoot "desktop\src-tauri\binaries\devkit-bridge-x86_64-pc-windows-msvc.exe")

Write-Host "[3/5] 同步前端与主题..." -ForegroundColor Cyan
$frontendThemes = Join-Path $RepoRoot "desktop\frontend\themes"
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $frontendThemes
Copy-Item -Recurse -Force (Join-Path $RepoRoot "desktop\themes") $frontendThemes

Write-Host "[4/5] 重新编译 devkit-desktop.exe..." -ForegroundColor Cyan
(Get-Item (Join-Path $RepoRoot "desktop\src-tauri\src\lib.rs")).LastWriteTime = Get-Date
Push-Location (Join-Path $RepoRoot "desktop\src-tauri")
try {
    & cargo tauri build --no-bundle
} finally {
    Pop-Location
}

Write-Host "[5/5] 更新 DevKit-Desktop-win64 并自动验真..." -ForegroundColor Cyan
$NativeOut = Join-Path $DistDir "DevKit-Desktop-win64"
New-Item -ItemType Directory -Force -Path $NativeOut | Out-Null
Copy-Item -Force (Join-Path $RepoRoot "desktop\src-tauri\target\release\devkit-desktop.exe") $NativeOut
Copy-Item -Force $BuiltExe $NativeOut
Start-Process (Join-Path $NativeOut "devkit-desktop.exe")

Start-Sleep -Seconds 4
Write-Host "--- 本机网桥与授权自检 ---" -ForegroundColor Green
& curl.exe --noproxy "*" -sS http://127.0.0.1:8765/_desktop/api/tunnel/status
Write-Host ""
