param(
    [string]$Repo = "",
    [int]$Port = 8765,
    [string]$SecretPath = ""
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$WinDir = Split-Path -Parent $ScriptDir

$PyExe = Join-Path $WinDir ".venv\Scripts\python.exe"
if (-not (Test-Path $PyExe)) {
    $PyCmd = Get-Command python -ErrorAction SilentlyContinue
    if ($PyCmd) { $PyExe = $PyCmd.Source } else { throw "Python not found. Run bootstrap first." }
}

$LocalCf = Join-Path $WinDir "bin\cloudflared.exe"
if (Test-Path $LocalCf) {
    $CloudflaredPath = $LocalCf
} else {
    $Cloudflared = Get-Command cloudflared -ErrorAction SilentlyContinue
    if ($Cloudflared) {
        $CloudflaredPath = $Cloudflared.Source
    } else {
        Write-Host "[!] cloudflared not found. Expected at: $LocalCf" -ForegroundColor Yellow
        exit 1
    }
}

if ([string]::IsNullOrWhiteSpace($SecretPath)) {
    $Bytes = New-Object byte[] 18
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($Bytes)
    $SecretPath = [Convert]::ToBase64String($Bytes).Replace("+", "-").Replace("/", "_").TrimEnd("=")
}

$BridgeScript = Join-Path $ScriptDir "remote_mcp_bridge.py"
$BridgeArgs = @($BridgeScript, "--host", "127.0.0.1", "--port", "$Port", "--secret-path", $SecretPath)
if (-not [string]::IsNullOrWhiteSpace($Repo)) {
    $BridgeArgs += @("--repo", $Repo)
}

Write-Host "[1/2] Starting local dev-turbo HTTP MCP server on 127.0.0.1:$Port..." -ForegroundColor Green
$BridgeProc = Start-Process -FilePath $PyExe -ArgumentList $BridgeArgs -PassThru -NoNewWindow

$TunnelLog = Join-Path $env:TEMP "cloudflared-devkit-$Port.log"
if (Test-Path $TunnelLog) { Remove-Item $TunnelLog -Force }

Write-Host "[2/2] Starting Cloudflare HTTPS quick tunnel..." -ForegroundColor Green
$TunnelProc = Start-Process -FilePath $CloudflaredPath -ArgumentList @("tunnel", "--url", "http://127.0.0.1:$Port", "--no-autoupdate", "--logfile", $TunnelLog) -PassThru -NoNewWindow

try {
    $PublicHost = $null
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Milliseconds 500
        if (Test-Path $TunnelLog) {
            $Content = Get-Content $TunnelLog -Raw -ErrorAction SilentlyContinue
            if ($Content -match "https://[a-zA-Z0-9-]+\.trycloudflare\.com") {
                $PublicHost = $Matches[0]
                break
            }
        }
    }

    if (-not $PublicHost) {
        Write-Host "[!] Timed out waiting for trycloudflare.com URL. Check log: $TunnelLog" -ForegroundColor Red
        exit 1
    }

    $FinalUrl = "$PublicHost/$SecretPath/mcp"
    Set-Clipboard -Value $FinalUrl

    Write-Host ""
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host " Remote HTTPS MCP URL is ready and copied to clipboard!" -ForegroundColor Green
    Write-Host " URL: $FinalUrl" -ForegroundColor Yellow
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "Paste (Ctrl+V) into Gemini Desktop -> MCP Server URL, then click Next."
    Write-Host "Keep this window open; press Ctrl+C to stop the server and tunnel."

    while (-not $BridgeProc.HasExited -and -not $TunnelProc.HasExited) {
        Start-Sleep -Seconds 1
    }
}
finally {
    if ($TunnelProc -and -not $TunnelProc.HasExited) { Stop-Process -Id $TunnelProc.Id -Force -ErrorAction SilentlyContinue }
    if ($BridgeProc -and -not $BridgeProc.HasExited) { Stop-Process -Id $BridgeProc.Id -Force -ErrorAction SilentlyContinue }
}
