param([ValidateRange(1024,65535)][int]$Port=8765,[string]$LanIP,[switch]$Foreground)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
if ($env:DISPLAY_DATA) { $dataDir = $env:DISPLAY_DATA } else { $dataDir = Join-Path $PSScriptRoot 'data' }
$pidFile = Join-Path $dataDir 'server.pid'
if (Test-Path $pidFile) { throw "Existing instance or stale PID. Check server.pid first." }
$arguments = @('run.py','--port',$Port)
if ($LanIP) {
    if ($LanIP -notmatch '^\d+\.\d+\.\d+\.\d+$') { throw "Invalid LAN IP" }
    $arguments += @('--lan',$LanIP)
}
if ($Foreground) {
    & .\.venv\Scripts\python.exe @arguments
    exit $LASTEXITCODE
}
$process = Start-Process -FilePath (Resolve-Path '.venv/Scripts/python.exe') -ArgumentList $arguments -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru
$base = "http://127.0.0.1:$Port"
for ($i=0; $i -lt 60; $i++) {
    Start-Sleep -Milliseconds 250
    if ($process.HasExited) { throw "Startup failed. Check port and data/server.log." }
    if (!(Test-Path $pidFile)) { continue }
    try { $ready = Invoke-RestMethod "$base/api/setup" -TimeoutSec 2 } catch { continue }
    Write-Output "Admin   $base/admin"
    Write-Output "Display $base/display"
    if ($LanIP) { Write-Output "LAN     http://${LanIP}:$Port/admin" }
    if ($ready.needed) { Write-Output "Setup   $(Join-Path $dataDir 'setup.txt')" }
    Write-Output "Pair    $(Join-Path $dataDir 'pair.txt')"
    exit 0
}
throw "Startup timeout. Check data/server.log."
