$ErrorActionPreference = "Continue"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$VenvPython = Join-Path $RepoRoot "windows\.venv\Scripts\python.exe"

Write-Host "[1/5] 接入 /_desktop/api/open-url 并运行权限代码解析单元测试..." -ForegroundColor Cyan
& $VenvPython (Join-Path $PSScriptRoot "patch_bridge_open_url.py")
& $VenvPython -m unittest (Join-Path $RepoRoot "windows\tests\test_desktop_tunnel.py") -v

Write-Host "[2/5] 停止旧进程并释放 8765 端口上的旧版网桥..." -ForegroundColor Cyan
Stop-Process -Name "devkit-desktop","devkit-bridge" -Force -ErrorAction SilentlyContinue
$oldConns = Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue
foreach ($c in $oldConns) {
    if ($c.OwningProcess -gt 0) {
        Write-Host "  已关闭占用的旧 8765 进程 PID=$($c.OwningProcess)" -ForegroundColor Yellow
        Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
    }
}

Write-Host "[3/5] 重新打包免 Python 后端 (devkit-bridge.exe)..." -ForegroundColor Cyan
$spec = Join-Path $PSScriptRoot "devkit_bridge.spec"
$DistDir = Join-Path $RepoRoot "desktop\dist"
$WorkDir = Join-Path $RepoRoot "desktop\build\pyinstaller"
& $VenvPython -m PyInstaller --noconfirm --distpath $DistDir --workpath $WorkDir $spec

$BuiltExe = Join-Path $DistDir "devkit-bridge.exe"
$TauriBinDir = Join-Path $RepoRoot "desktop\src-tauri\binaries"
New-Item -ItemType Directory -Force -Path $TauriBinDir | Out-Null
Copy-Item -Force $BuiltExe (Join-Path $TauriBinDir "devkit-bridge-x86_64-pc-windows-msvc.exe")

Write-Host "[4/5] 重新编译原生桌面主程序 (devkit-desktop.exe)..." -ForegroundColor Cyan
(Get-Item (Join-Path $RepoRoot "desktop\src-tauri\src\lib.rs")).LastWriteTime = Get-Date
Push-Location (Join-Path $RepoRoot "desktop\src-tauri")
try {
    & cargo tauri build --no-bundle
} finally {
    Pop-Location
}

Write-Host "[5/5] 更新 DevKit-Desktop-win64 并启动新版..." -ForegroundColor Cyan
$NativeOut = Join-Path $DistDir "DevKit-Desktop-win64"
New-Item -ItemType Directory -Force -Path $NativeOut | Out-Null
Copy-Item -Force (Join-Path $RepoRoot "desktop\src-tauri\target\release\devkit-desktop.exe") $NativeOut
Copy-Item -Force $BuiltExe $NativeOut
Start-Process (Join-Path $NativeOut "devkit-desktop.exe")
Write-Host "修复完成！已启动新版，请点击固定域名模式测试自动弹窗与权限代码展示。" -ForegroundColor Green
