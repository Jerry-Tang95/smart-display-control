param([ValidateRange(1024,65535)][int]$Port=8765)
$ErrorActionPreference = "Stop"
$edge = Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe'
if ($env:DISPLAY_DATA) { $dataDir = $env:DISPLAY_DATA } else { $dataDir = Join-Path $PSScriptRoot 'data' }
$code = (Get-Content -Raw -LiteralPath (Join-Path $dataDir 'pair.txt')).Trim()
$url = "http://127.0.0.1:$Port/display#$code"
Start-Process -FilePath $edge -ArgumentList @('--kiosk',$url,'--edge-kiosk-type=fullscreen','--no-first-run')
