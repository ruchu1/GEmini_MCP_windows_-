$ErrorActionPreference = "Continue"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$DistDir = Join-Path $RepoRoot "desktop\dist"
$NativeOut = Join-Path $DistDir "DevKit-Desktop-win64"

Write-Host "[1/4] 停止旧进程..." -ForegroundColor Cyan
Stop-Process -Name "devkit-desktop","devkit-bridge" -Force -ErrorAction SilentlyContinue

Write-Host "[2/4] 同步主题并编译原生桌面端 (直接静默拉起同目录 devkit-bridge.exe)..." -ForegroundColor Cyan
$frontendThemes = Join-Path $RepoRoot "desktop\frontend\themes"
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $frontendThemes
Copy-Item -Recurse -Force (Join-Path $RepoRoot "desktop\themes") $frontendThemes

Push-Location (Join-Path $RepoRoot "desktop\src-tauri")
try {
    & cargo tauri build --no-bundle
} finally {
    Pop-Location
}

Write-Host "[3/4] 更新 DevKit-Desktop-win64 并启动..." -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path $NativeOut | Out-Null
Copy-Item -Force (Join-Path $RepoRoot "desktop\src-tauri\target\release\devkit-desktop.exe") $NativeOut
if (Test-Path (Join-Path $DistDir "devkit-bridge.exe")) {
    Copy-Item -Force (Join-Path $DistDir "devkit-bridge.exe") $NativeOut
}
Start-Process (Join-Path $NativeOut "devkit-desktop.exe")

Write-Host "[4/4] 验证 8765 端口是否由客户端自动静默拉起..." -ForegroundColor Cyan
Start-Sleep -Seconds 3
$conn = Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue
if ($conn) {
    Write-Host "成功！8765 端口已在后台静默监听 (PID=$($conn[0].OwningProcess))。" -ForegroundColor Green
} else {
    Write-Host "警告：8765 端口暂未检测到，请检查 $env:APPDATA\gemini-desktop-devkit\bridge.log" -ForegroundColor Yellow
}
