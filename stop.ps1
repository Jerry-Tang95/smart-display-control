$ErrorActionPreference = "Stop"
if ($env:DISPLAY_DATA) { $dataDir = $env:DISPLAY_DATA } else { $dataDir = Join-Path $PSScriptRoot 'data' }
$pidFile = Join-Path $dataDir 'server.pid'
if (!(Test-Path $pidFile)) { Write-Output "Stopped"; exit 0 }
$serverId = [int](Get-Content -LiteralPath $pidFile)
$instance = Get-CimInstance Win32_Process -Filter "ProcessId=$serverId"
if (!$instance -or $instance.CommandLine -notmatch 'run.py') { throw "Stale server.pid, check process before clearing it." }
New-Item -ItemType File -Force -Path (Join-Path $dataDir 'server.stop') | Out-Null
for ($i=0; $i -lt 80; $i++) {
    if (!(Test-Path $pidFile)) { Write-Output "Stopped"; exit 0 }
    Start-Sleep -Milliseconds 250
}
throw "Stop timeout. Check server.log."
