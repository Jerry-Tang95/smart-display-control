param([string]$Wheelhouse)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
if (!(Test-Path .venv/Scripts/python.exe)) {
    py -3.12 -m venv .venv
    if ($LASTEXITCODE) { throw "Unable to create virtual environment" }
}
$pipArgs = @('-m','pip','install','--disable-pip-version-check','-r','requirements.txt')
if ($Wheelhouse) { $pipArgs += @('--no-index','--find-links',$Wheelhouse) }
& .\.venv\Scripts\python.exe @pipArgs
if ($LASTEXITCODE) { throw "Installation failed" }
$sqliteArgs = @('-B','sqlite_runtime.py')
if ($Wheelhouse) { $sqliteArgs += @('--cache',$Wheelhouse) }
& .\.venv\Scripts\python.exe @sqliteArgs
if ($LASTEXITCODE) { throw "Project SQLite installation failed" }
.\check.ps1
