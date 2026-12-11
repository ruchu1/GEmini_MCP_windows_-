$ErrorActionPreference = "Continue"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$VenvPython = Join-Path $RepoRoot "windows\.venv\Scripts\python.exe"

Write-Host "[1/6] 接入后端静默 DevTunnel 与官方 MCP API..." -ForegroundColor Cyan
& $VenvPython (Join-Path $PSScriptRoot "patch_bridge_tunnel_api.py")
& $VenvPython -m unittest (Join-Path $RepoRoot "windows\tests\test_desktop_tunnel.py") -v

Write-Host "[2/6] 将 desktop_tunnel 加入 PyInstaller 隐藏导入列表..." -ForegroundColor Cyan
$spec = Join-Path $PSScriptRoot "devkit_bridge.spec"
$specTxt = Get-Content -Raw -Encoding UTF8 $spec
if ($specTxt -notmatch '"desktop_tunnel"') {
    $specTxt = $specTxt.Replace('"desktop_skills",', '"desktop_skills",`n        "desktop_tunnel",')
    [System.IO.File]::WriteAllText($spec, $specTxt, [System.Text.UTF8Encoding]::new($false))
}

Write-Host "[3/6] 在前端 index.html 引入固定域名与官方 MCP 管理模块..." -ForegroundColor Cyan
$indexHtml = Join-Path $RepoRoot "desktop\frontend\index.html"
$htmlTxt = Get-Content -Raw -Encoding UTF8 $indexHtml
if ($htmlTxt -notmatch 'tunnel-mcp-manager\.js') {
    $htmlTxt = $htmlTxt.Replace("</body>", "  <script src=`"tunnel-mcp-manager.js`"></script>`n</body>")
    [System.IO.File]::WriteAllText($indexHtml, $htmlTxt, [System.Text.UTF8Encoding]::new($false))
}

Write-Host "[4/6] 同步主题并重新打包免 Python 后端 (devkit-bridge.exe)..." -ForegroundColor Cyan
Stop-Process -Name "devkit-desktop" -Force -ErrorAction SilentlyContinue
Stop-Process -Name "devkit-bridge" -Force -ErrorAction SilentlyContinue
$frontendThemes = Join-Path $RepoRoot "desktop\frontend\themes"
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $frontendThemes
Copy-Item -Recurse -Force (Join-Path $RepoRoot "desktop\themes") $frontendThemes

$DistDir = Join-Path $RepoRoot "desktop\dist"
$WorkDir = Join-Path $RepoRoot "desktop\build\pyinstaller"
& $VenvPython -m PyInstaller --noconfirm --distpath $DistDir --workpath $WorkDir $spec

$BuiltExe = Join-Path $DistDir "devkit-bridge.exe"
$TauriBinDir = Join-Path $RepoRoot "desktop\src-tauri\binaries"
New-Item -ItemType Directory -Force -Path $TauriBinDir | Out-Null
Copy-Item -Force $BuiltExe (Join-Path $TauriBinDir "devkit-bridge-x86_64-pc-windows-msvc.exe")

Write-Host "[5/6] 重新编译原生桌面端 (devkit-desktop.exe)..." -ForegroundColor Cyan
(Get-Item (Join-Path $RepoRoot "desktop\src-tauri\src\lib.rs")).LastWriteTime = Get-Date
Push-Location (Join-Path $RepoRoot "desktop\src-tauri")
try {
    & cargo tauri build --no-bundle
} finally {
    Pop-Location
}

Write-Host "[6/6] 更新 DevKit-Desktop-win64 并启动新版..." -ForegroundColor Cyan
$NativeOut = Join-Path $DistDir "DevKit-Desktop-win64"
New-Item -ItemType Directory -Force -Path $NativeOut | Out-Null
Copy-Item -Force (Join-Path $RepoRoot "desktop\src-tauri\target\release\devkit-desktop.exe") $NativeOut
Copy-Item -Force $BuiltExe $NativeOut
Copy-Item -Recurse -Force (Join-Path $RepoRoot "desktop\themes") (Join-Path $NativeOut "themes")
Copy-Item -Recurse -Force (Join-Path $RepoRoot "skills") (Join-Path $NativeOut "skills")
Start-Process (Join-Path $NativeOut "devkit-desktop.exe")
Write-Host "升级完成！已启动新版 一键版MCP_Gemini。" -ForegroundColor Green
