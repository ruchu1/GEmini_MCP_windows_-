@echo off
setlocal
set "TARGET_PORT=%~1"
if "%TARGET_PORT%"=="" set "TARGET_PORT=8765"

echo === Cleaning up DevKit / DevTunnel / Port %TARGET_PORT% ===

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$port = [int]'%TARGET_PORT%';" ^
  "$names = @('devkit-bridge','devkit-desktop','devtunnel','cloudflared');" ^
  "foreach ($n in $names) {" ^
  "  $procs = Get-Process -Name $n -ErrorAction SilentlyContinue;" ^
  "  foreach ($p in $procs) {" ^
  "    Write-Host ('[KILL] ' + $p.ProcessName + ' (PID ' + $p.Id + ')');" ^
  "    Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue;" ^
  "  }" ^
  "}" ^
  "$listeners = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue;" ^
  "foreach ($l in $listeners) {" ^
  "  $pidVal = [int]$l.OwningProcess;" ^
  "  if ($pidVal -gt 4) {" ^
  "    $proc = Get-Process -Id $pidVal -ErrorAction SilentlyContinue;" ^
  "    $pname = if ($proc) { $proc.ProcessName } else { 'unknown' };" ^
  "    Write-Host ('[KILL PORT ' + $port + '] ' + $pname + ' (PID ' + $pidVal + ')');" ^
  "    Stop-Process -Id $pidVal -Force -ErrorAction SilentlyContinue;" ^
  "  }" ^
  "}" ^
  "Start-Sleep -Milliseconds 500;" ^
  "$remProc = (Get-Process -Name $names -ErrorAction SilentlyContinue | Measure-Object).Count;" ^
  "$remPort = (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Measure-Object).Count;" ^
  "Write-Host ('Remaining target processes : ' + $remProc);" ^
  "Write-Host ('Remaining port ' + $port + ' listeners: ' + $remPort);"

echo.
pause
