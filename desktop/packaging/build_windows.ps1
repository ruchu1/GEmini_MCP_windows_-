param(
    [switch]$SkipTauri,
    [switch]$Clean
)

$ErrorActionPreference = "Continue"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$VenvPython = Join-Path $RepoRoot "windows\.venv\Scripts\python.exe"
$SpecFile = Join-Path $PSScriptRoot "devkit_bridge.spec"
$DistDir = Join-Path $RepoRoot "desktop\dist"
$WorkDir = Join-Path $RepoRoot "desktop\build\pyinstaller"
$TauriBinDir = Join-Path $RepoRoot "desktop\src-tauri\binaries"
$SidecarName = "devkit-bridge-x86_64-pc-windows-msvc.exe"

if (-not (Test-Path $VenvPython)) {
    throw "未找到项目虚拟环境 Python: $VenvPython"
}

Write-Host "[1/4] 检查 PyInstaller..." -ForegroundColor Cyan
& $VenvPython -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "正在虚拟环境中安装 PyInstaller..." -ForegroundColor Yellow
    & $VenvPython -m pip install --upgrade pyinstaller
}

if ($Clean) {
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $DistDir, $WorkDir
}

Write-Host "[2/4] 打包免 Python 独立后端引擎 (devkit-bridge.exe，内置 7 个 Skill)..." -ForegroundColor Cyan
Stop-Process -Name "devkit-desktop","devkit-bridge" -Force -ErrorAction SilentlyContinue
& $VenvPython -m PyInstaller --noconfirm --distpath $DistDir --workpath $WorkDir $SpecFile
$BuiltExe = Join-Path $DistDir "devkit-bridge.exe"
if (-not (Test-Path $BuiltExe)) {
    throw "PyInstaller 打包失败，未生成 $BuiltExe"
}

Write-Host "[3/4] 同步 Sidecar 与主题到前端/Tauri 并生成绿色便携包..." -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path $TauriBinDir | Out-Null
Copy-Item -Force $BuiltExe (Join-Path $TauriBinDir $SidecarName)

$FrontendThemesDir = Join-Path $RepoRoot "desktop\frontend\themes"
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $FrontendThemesDir
Copy-Item -Recurse -Force (Join-Path $RepoRoot "desktop\themes") $FrontendThemesDir

$PortableDir = Join-Path $DistDir "DevKit-Portable-win64"
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $PortableDir
New-Item -ItemType Directory -Force -Path $PortableDir | Out-Null
Copy-Item -Force $BuiltExe (Join-Path $PortableDir "devkit-bridge.exe")
Copy-Item -Recurse -Force (Join-Path $RepoRoot "desktop\frontend") (Join-Path $PortableDir "frontend")
Copy-Item -Recurse -Force (Join-Path $RepoRoot "desktop\themes") (Join-Path $PortableDir "themes")
Copy-Item -Recurse -Force (Join-Path $RepoRoot "skills") (Join-Path $PortableDir "skills")
Copy-Item -Force (Join-Path $RepoRoot "windows\engine\stop_mcp_cleanup.cmd") (Join-Path $PortableDir "一键停止并释放8765端口.cmd")

$PortableBat = @"
@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动 DevKit 本地引擎 (免 Python)...
start "" /b "%~dp0devkit-bridge.exe" --use-desktop-config --host 127.0.0.1 --port 8765
timeout /t 2 /nobreak >nul
start "" "%~dp0frontend\index.html"
"@
Set-Content -Path (Join-Path $PortableDir "启动-DevKit.bat") -Value $PortableBat -Encoding UTF8

$ExportSkillsBat = @"
@echo off
chcp 65001 >nul
"%~dp0devkit-bridge.exe" skills export "%USERPROFILE%\.gemini\skills"
pause
"@
Set-Content -Path (Join-Path $PortableDir "一键导出7个Skills.bat") -Value $ExportSkillsBat -Encoding UTF8

Write-Host "绿色便携包已生成: $PortableDir" -ForegroundColor Green

if ($SkipTauri) {
    Write-Host "[4/4] 已跳过 Tauri 安装包构建 (-SkipTauri)。" -ForegroundColor Yellow
    exit 0
}

Write-Host "[4/4] 检查 Rust / Tauri CLI 并构建原生安装包 (.msi / .exe)..." -ForegroundColor Cyan
$CargoCmd = Get-Command cargo -ErrorAction SilentlyContinue
if (-not $CargoCmd) {
    Write-Host "未检测到 Rust/cargo，已保留免 Python 绿色便携包。安装 Rust (https://rustup.rs) 与 cargo install tauri-cli --version ^2 后重新运行即可产出 .msi/.exe 安装包。" -ForegroundColor Yellow
    exit 0
}

Push-Location (Join-Path $RepoRoot "desktop\src-tauri")
try {
    & cargo tauri build
} finally {
    Pop-Location
}

$TauriExe = Join-Path $RepoRoot "desktop\src-tauri\target\release\devkit-desktop.exe"
if (Test-Path $TauriExe) {
    $NativeOut = Join-Path $DistDir "DevKit-Desktop-win64"
    New-Item -ItemType Directory -Force -Path $NativeOut | Out-Null
    Copy-Item -Force $TauriExe $NativeOut
    Copy-Item -Force $BuiltExe $NativeOut
    Copy-Item -Force (Join-Path $PortableDir "一键导出7个Skills.bat") $NativeOut
    Copy-Item -Force (Join-Path $RepoRoot "windows\engine\stop_mcp_cleanup.cmd") (Join-Path $NativeOut "一键停止并释放8765端口.cmd")
    Write-Host "原生免安装桌面版已生成: $NativeOut" -ForegroundColor Green
}
