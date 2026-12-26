param([int]$Port=8765)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
if ($env:DISPLAY_DATA) { $dataDir = $env:DISPLAY_DATA } else { $dataDir = Join-Path $PSScriptRoot 'data' }
$pidFile = Join-Path $dataDir 'server.pid'
if (Test-Path $pidFile) { throw "Stop active server before starting the watchdog." }
while ($true) {
    & .\.venv\Scripts\python.exe run.py --port $Port
    if ($LASTEXITCODE -eq 0) { break }
    if (Test-Path $pidFile) {
        $serverId = [int](Get-Content -LiteralPath $pidFile)
        if (Get-Process -Id $serverId -ErrorAction SilentlyContinue) { throw "Active PID" }
        Remove-Item -LiteralPath $pidFile
    }
    Start-Sleep -Seconds 5
}
