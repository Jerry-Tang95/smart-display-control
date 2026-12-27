param([ValidateRange(1024,65535)][int]$Port=8765,[switch]$CheckOnly)
$ErrorActionPreference = "Stop"
$edge = Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe'
if ($env:DISPLAY_DATA) { $dataDir = $env:DISPLAY_DATA } else { $dataDir = Join-Path $PSScriptRoot 'data' }
$serverId = [int](Get-Content -LiteralPath (Join-Path $dataDir 'server.pid') -Raw)
$record = Get-Content -LiteralPath (Join-Path $dataDir 'server.port') -Raw
if ($record -notmatch '^([0-9]+):([0-9]+)$' -or [int]$Matches[1] -ne $serverId) {
    throw "Cannot verify this player's service address. Start the local service first."
}
$activePort = [int]$Matches[2]
if ($activePort -lt 1024 -or $activePort -gt 65535 -or
    ($PSBoundParameters.ContainsKey('Port') -and $Port -ne $activePort)) {
    throw "The requested port does not match this player's service."
}
$Port = $activePort
$owner = Get-NetTCPConnection -LocalAddress '127.0.0.1' -LocalPort $Port -State Listen
if ($owner.OwningProcess -ne $serverId) { throw "Service ownership changed. Check the local instance." }
if ($CheckOnly) {
    Write-Output "Verified local display http://127.0.0.1:$Port/display"
    return
}
$code = (Get-Content -Raw -LiteralPath (Join-Path $dataDir 'pair.txt')).Trim()
$url = "http://127.0.0.1:$Port/display#$code"
Start-Process -FilePath $edge -ArgumentList @('--kiosk',$url,'--edge-kiosk-type=fullscreen','--no-first-run')
