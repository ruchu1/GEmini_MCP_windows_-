$ErrorActionPreference = "Continue"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$VenvPython = Join-Path $RepoRoot "windows\.venv\Scripts\python.exe"
$Spec = Join-Path $PSScriptRoot "devkit_bridge.spec"
$DistDir = Join-Path $RepoRoot "desktop\dist"
$WorkDir = Join-Path $RepoRoot "desktop\build\pyinstaller"

Write-Host "[1/5] 停止旧进程并重新打包 devkit-bridge.exe (修复无黑框标准输出流)..." -ForegroundColor Cyan
Stop-Process -Name "devkit-desktop","devkit-bridge" -Force -ErrorAction SilentlyContinue
& $VenvPython -m PyInstaller --noconfirm --distpath $DistDir --workpath $WorkDir $Spec

$BuiltExe = Join-Path $DistDir "devkit-bridge.exe"
Copy-Item -Force $BuiltExe (Join-Path $RepoRoot "desktop\src-tauri\binaries\devkit-bridge-x86_64-pc-windows-msvc.exe")

Write-Host "[2/5] 自检 devkit-bridge.exe 是否能正常监听 8765..." -ForegroundColor Cyan
$testProc = Start-Process $BuiltExe -ArgumentList "--use-desktop-config --host 127.0.0.1 --port 8765" -PassThru
Start-Sleep -Seconds 3
$alive = -not $testProc.HasExited
$statusOut = curl.exe --noproxy "*" -sS http://127.0.0.1:8765/_desktop/api/tunnel/status
Stop-Process -Id $testProc.Id -Force -ErrorAction SilentlyContinue
Write-Host "Sidecar 存活=$alive | API 返回: $statusOut" -ForegroundColor Green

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

Write-Host "[5/5] 更新 DevKit-Desktop-win64 并启动..." -ForegroundColor Cyan
$NativeOut = Join-Path $DistDir "DevKit-Desktop-win64"
New-Item -ItemType Directory -Force -Path $NativeOut | Out-Null
Copy-Item -Force (Join-Path $RepoRoot "desktop\src-tauri\target\release\devkit-desktop.exe") $NativeOut
Copy-Item -Force $BuiltExe $NativeOut
Start-Process (Join-Path $NativeOut "devkit-desktop.exe")
