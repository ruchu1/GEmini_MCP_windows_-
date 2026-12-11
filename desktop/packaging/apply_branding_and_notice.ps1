param(
    [string]$RepoUrl = ""
)

$ErrorActionPreference = "Continue"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$NewTitle = "一键版MCP_Gemini"

if ([string]::IsNullOrWhiteSpace($RepoUrl)) {
    $gitOrigin = (& git -C $RepoRoot remote get-url origin 2>$null)
    if ($gitOrigin) {
        $RepoUrl = ($gitOrigin.Trim() -replace "^git@github\.com:", "https://github.com/" -replace "\.git$", "")
    } else {
        $RepoUrl = "https://github.com/gemini-desktop-devkit/gemini-desktop-devkit"
    }
}

Write-Host "[1/4] 更新窗口标题与托盘名称为: $NewTitle" -ForegroundColor Cyan
Write-Host "      项目源地址: $RepoUrl" -ForegroundColor Gray

# 1. tauri.conf.json
$tauriConf = Join-Path $RepoRoot "desktop\src-tauri\tauri.conf.json"
if (Test-Path $tauriConf) {
    $c = Get-Content -Raw -Encoding UTF8 $tauriConf
    $c = [regex]::Replace($c, '"title"\s*:\s*"[^"]*"', "`"title`": `"$NewTitle`"")
    [System.IO.File]::WriteAllText($tauriConf, $c, [System.Text.UTF8Encoding]::new($false))
}

# 2. src-tauri/src/lib.rs
$libRs = Join-Path $RepoRoot "desktop\src-tauri\src\lib.rs"
if (Test-Path $libRs) {
    $c = Get-Content -Raw -Encoding UTF8 $libRs
    $c = [regex]::Replace($c, '\.tooltip\("[^"]*"\)', ".tooltip(`"$NewTitle`")")
    [System.IO.File]::WriteAllText($libRs, $c, [System.Text.UTF8Encoding]::new($false))
    (Get-Item $libRs).LastWriteTime = Get-Date
}

# 3. desktop/frontend/startup-notice.js
$noticeJs = Join-Path $RepoRoot "desktop\frontend\startup-notice.js"
$noticeTpl = Get-Content -Raw -Encoding UTF8 $noticeJs
$noticeOut = $noticeTpl.Replace("__PROJECT_SOURCE_URL__", $RepoUrl)
[System.IO.File]::WriteAllText($noticeJs, $noticeOut, [System.Text.UTF8Encoding]::new($false))

# 4. desktop/frontend/index.html
$indexHtml = Join-Path $RepoRoot "desktop\frontend\index.html"
if (Test-Path $indexHtml) {
    $c = Get-Content -Raw -Encoding UTF8 $indexHtml
    $c = [regex]::Replace($c, '<title>.*?</title>', "<title>$NewTitle</title>")
    $c = $c.Replace("DevKit · 云海工作台", $NewTitle).Replace("DevKit·云海工作台", $NewTitle).Replace("云海工作台", $NewTitle)
    if ($c -notmatch 'startup-notice\.js') {
        $c = $c.Replace("</body>", "  <script src=`"startup-notice.js`"></script>`n</body>")
    }
    [System.IO.File]::WriteAllText($indexHtml, $c, [System.Text.UTF8Encoding]::new($false))
}

Write-Host "[2/4] 同步主题目录到前端资源..." -ForegroundColor Cyan
$frontendThemes = Join-Path $RepoRoot "desktop\frontend\themes"
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $frontendThemes
Copy-Item -Recurse -Force (Join-Path $RepoRoot "desktop\themes") $frontendThemes

Write-Host "[3/4] 重新编译原生桌面主程序..." -ForegroundColor Cyan
Stop-Process -Name "devkit-desktop" -Force -ErrorAction SilentlyContinue
Push-Location (Join-Path $RepoRoot "desktop\src-tauri")
try {
    & cargo tauri build --no-bundle
} finally {
    Pop-Location
}

Write-Host "[4/4] 更新免安装独立目录并启动预览..." -ForegroundColor Cyan
$nativeExe = Join-Path $RepoRoot "desktop\src-tauri\target\release\devkit-desktop.exe"
$distOut = Join-Path $RepoRoot "desktop\dist\DevKit-Desktop-win64"
if (Test-Path $nativeExe) {
    New-Item -ItemType Directory -Force -Path $distOut | Out-Null
    Copy-Item -Force $nativeExe (Join-Path $distOut "devkit-desktop.exe")
    Start-Process (Join-Path $distOut "devkit-desktop.exe")
    Write-Host "完成！已启动新版 $NewTitle。" -ForegroundColor Green
}
