$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
py -3.12 -c "import sys,sqlite3; print(sys.version); print('System Python SQLite',sqlite3.sqlite_version)"
if ($LASTEXITCODE) { throw "Install Python 3.12 x64 and Python Launcher." }
$edge = Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe'
if (Test-Path $edge) { (Get-Item $edge).VersionInfo.ProductVersion } else { Write-Warning "Edge not found" }
Get-PSDrive -Name (Get-Item .).PSDrive.Name | Select-Object Used,Free
if (Test-Path .venv/Scripts/python.exe) {
    .\.venv\Scripts\python.exe -B -c "from sqlite_runtime import DLL, VERSION, sqlite3; print('Player SQLite',sqlite3.sqlite_version); assert DLL.is_file() and sqlite3.sqlite_version == VERSION; import qrcodegen"
    if ($LASTEXITCODE) { throw "Run install.ps1 to update the project dependencies." }
    .\.venv\Scripts\python.exe -m pip check
    if ($LASTEXITCODE) { throw "Dependency check failed" }
}
