param(
    [string]$Repo = "",
    [int]$Port = 8765,
    [string]$SecretPath = "",
    [string]$TunnelId = "",
    [switch]$RotateSecret
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$WinDir = Split-Path -Parent $ScriptDir
$RepoRoot = Split-Path -Parent $WinDir

# Load persisted defaults from %APPDATA%\gemini-desktop-devkit\config.json when args are omitted
$ConfigPath = Join-Path $env:APPDATA "gemini-desktop-devkit\config.json"
if (Test-Path $ConfigPath) {
    try {
        $Cfg = Get-Content $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ([string]::IsNullOrWhiteSpace($Repo) -and $Cfg.repo_dir) { $Repo = [string]$Cfg.repo_dir }
        if ([string]::IsNullOrWhiteSpace($SecretPath) -and $Cfg.secret_path) { $SecretPath = [string]$Cfg.secret_path }
        if ([string]::IsNullOrWhiteSpace($TunnelId) -and $Cfg.tunnel_id) { $TunnelId = [string]$Cfg.tunnel_id }
    } catch {
        Write-Host "[!] Warning: Could not parse $ConfigPath, using CLI/generated defaults." -ForegroundColor Yellow
    }
}

# Refresh PATH so winget-installed devtunnel works even in older shells
$MachinePath = [System.Environment]::GetEnvironmentVariable("Path", "Machine")
$UserPath = [System.Environment]::GetEnvironmentVariable("Path", "User")
$env:Path = "$MachinePath;$UserPath"

# 1. Locate Python in windows\.venv (multi-candidate fallback)
$PyCandidates = @(
    (Join-Path $WinDir ".venv\Scripts\python.exe"),
    (Join-Path $ScriptDir ".venv\Scripts\python.exe"),
    (Join-Path $RepoRoot "windows\.venv\Scripts\python.exe")
)
$PyExe = $PyCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $PyExe) {
    throw "Virtual environment not found. Checked: $($PyCandidates -join ', '). Run bootstrap first."
}

# 2. Locate devtunnel.exe
$DevTunnelCmd = Get-Command devtunnel -ErrorAction SilentlyContinue
if ($DevTunnelCmd) {
    $DevTunnelExe = $DevTunnelCmd.Source
} else {
    $PkgMatch = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Microsoft.devtunnel*\devtunnel.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($PkgMatch) {
        $DevTunnelExe = $PkgMatch.FullName
    } else {
        throw "devtunnel not found. Install via: winget install --id Microsoft.devtunnel --source winget"
    }
}

# 3. Verify devtunnel login status
$UserShow = & $DevTunnelExe user show 2>&1 | Out-String
if ($LASTEXITCODE -ne 0 -or $UserShow -match "Not logged in") {
    Write-Host "[!] devtunnel is not logged in." -ForegroundColor Yellow
    Write-Host "    Run: devtunnel user login -e -d   (or -g -d for GitHub)" -ForegroundColor Yellow
    exit 1
}

# 4. Check if local port is already in use
$PortInUse = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($PortInUse) {
    Write-Host "[!] Port $Port is already listening (PID: $($PortInUse[0].OwningProcess))." -ForegroundColor Yellow
    Write-Host "    Stop the existing process or pass -Port <other_port>." -ForegroundColor Yellow
    exit 1
}

# 5. Prepare secret path
if ($RotateSecret -or [string]::IsNullOrWhiteSpace($SecretPath)) {
    $Bytes = New-Object byte[] 18
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($Bytes)
    $SecretPath = [Convert]::ToBase64String($Bytes).Replace("+", "-").Replace("/", "_").TrimEnd("=")
}

$BridgeScript = Join-Path $ScriptDir "remote_mcp_bridge.py"
$BridgeArgs = @($BridgeScript, "--use-desktop-config", "--host", "127.0.0.1", "--port", "$Port", "--secret-path", $SecretPath)
if (-not [string]::IsNullOrWhiteSpace($Repo) -and (Test-Path $Repo)) {
    $BridgeArgs += @("--repo", $Repo)
}

$BridgeOutLog = Join-Path $env:TEMP "devkit-bridge-$Port.out.log"
$BridgeErrLog = Join-Path $env:TEMP "devkit-bridge-$Port.err.log"
$TunnelOutLog = Join-Path $env:TEMP "devkit-devtunnel-$Port.out.log"
$TunnelErrLog = Join-Path $env:TEMP "devkit-devtunnel-$Port.err.log"
foreach ($f in @($BridgeOutLog, $BridgeErrLog, $TunnelOutLog, $TunnelErrLog)) {
    if (Test-Path $f) { Remove-Item $f -Force }
}

$BridgeProc = $null
$TunnelProc = $null

try {
    Write-Host "[1/2] Starting local dev-turbo MCP bridge on 127.0.0.1:$Port..." -ForegroundColor Green
    $BridgeProc = Start-Process -FilePath $PyExe -ArgumentList $BridgeArgs -PassThru -NoNewWindow `
        -RedirectStandardOutput $BridgeOutLog -RedirectStandardError $BridgeErrLog

    $Healthy = $false
    for ($i = 0; $i -lt 30; $i++) {
        if ($BridgeProc.HasExited) {
            $ErrText = (Get-Content $BridgeErrLog -Raw -ErrorAction SilentlyContinue)
            throw "Local MCP bridge exited early (code $($BridgeProc.ExitCode)): $ErrText"
        }
        try {
            $Resp = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 2 -UseBasicParsing
            if ($Resp.StatusCode -eq 200) {
                $Healthy = $true
                break
            }
        } catch {
            Start-Sleep -Milliseconds 300
        }
    }
    if (-not $Healthy) {
        throw "Timed out waiting for http://127.0.0.1:$Port/health"
    }

    $UseExisting = $false
    if (-not [string]::IsNullOrWhiteSpace($TunnelId)) {
        & $DevTunnelExe show $TunnelId *> $null
        if ($LASTEXITCODE -eq 0) {
            $UseExisting = $true
        }
    }

    if ($UseExisting) {
        Write-Host "[2/2] Resuming devtunnel ($TunnelId)..." -ForegroundColor Green
        $TunnelArgs = @("host", $TunnelId, "-a")
    } else {
        Write-Host "[2/2] Creating new devtunnel for port $Port..." -ForegroundColor Green
        $TunnelArgs = @("host", "-p", "$Port", "-a", "--protocol", "http")
    }

    $TunnelProc = Start-Process -FilePath $DevTunnelExe -ArgumentList $TunnelArgs -PassThru -NoNewWindow `
        -RedirectStandardOutput $TunnelOutLog -RedirectStandardError $TunnelErrLog

    $PublicHost = $null
    for ($i = 0; $i -lt 40; $i++) {
        if ($TunnelProc.HasExited) {
            $TErr = (Get-Content $TunnelErrLog -Raw -ErrorAction SilentlyContinue)
            $TOut = (Get-Content $TunnelOutLog -Raw -ErrorAction SilentlyContinue)
            throw "devtunnel exited early (code $($TunnelProc.ExitCode)): $TOut $TErr"
        }
        Start-Sleep -Milliseconds 500
        if (Test-Path $TunnelOutLog) {
            $Content = Get-Content $TunnelOutLog -Raw -ErrorAction SilentlyContinue
            if ($Content -match "https://[a-zA-Z0-9-]+\.[a-z0-9]+\.devtunnels\.ms") {
                $PublicHost = $Matches[0]
                break
            }
        }
    }

    if (-not $PublicHost) {
        throw "Timed out waiting for devtunnels.ms URL. Check log: $TunnelOutLog"
    }

    $FinalUrl = "$PublicHost/$SecretPath/mcp"
    Set-Clipboard -Value $FinalUrl

    Write-Host ""
    Write-Host "======================================================================" -ForegroundColor Cyan
    Write-Host " Dev Turbo Remote MCP is ONLINE and copied to clipboard!" -ForegroundColor Green
    Write-Host " MCP URL : $FinalUrl" -ForegroundColor Yellow
    if (-not [string]::IsNullOrWhiteSpace($Repo)) {
        Write-Host " Repo    : $Repo" -ForegroundColor Gray
    }
    Write-Host "======================================================================" -ForegroundColor Cyan
    Write-Host "Keep this window open while using Gemini Desktop."
    Write-Host "Press Ctrl+C to stop both the local MCP bridge and devtunnel."

    while (-not $BridgeProc.HasExited -and -not $TunnelProc.HasExited) {
        Start-Sleep -Seconds 1
    }

    Write-Host "[!] A background process exited unexpectedly. Check logs in $env:TEMP" -ForegroundColor Red
}
finally {
    if ($TunnelProc -and -not $TunnelProc.HasExited) {
        Stop-Process -Id $TunnelProc.Id -Force -ErrorAction SilentlyContinue
    }
    if ($BridgeProc -and -not $BridgeProc.HasExited) {
        Stop-Process -Id $BridgeProc.Id -Force -ErrorAction SilentlyContinue
    }
}
