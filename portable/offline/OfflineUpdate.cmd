@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
title Smart Display - @TARGET@
set "SD_OFFLINE_FILES=%~dp0files"
set "SD_OFFLINE_START=%~1"
echo 广大医院互动展厅   离线更新至 @TARGET@
echo 请选择原播放器目录中的 Start.cmd 文件。仅选择文件，不会执行启动脚本。
echo.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -STA -Command ^
  "$ErrorActionPreference='Stop'; try {" ^
  "$files=$env:SD_OFFLINE_FILES; $start=$env:SD_OFFLINE_START;" ^
  "function CheckFile([string]$p,[string]$sha){ if(![IO.File]::Exists($p)){ throw '文件缺失，请将离线更新包完整解压到独立文件夹，重新选择原播放器。' }; $h=[Security.Cryptography.SHA256]::Create(); $f=[IO.File]::OpenRead($p); try{ if([BitConverter]::ToString($h.ComputeHash($f)).Replace('-','') -ne $sha){ throw 'SHA-256 校验失败，请检查更新包和所选播放器。' } }finally{ $f.Dispose(); $h.Dispose() } };" ^
  "$worker=Join-Path $files 'install.py'; CheckFile $worker '@WORKER_SHA256@'; CheckFile (Join-Path $files 'update.py') '@HELPER_SHA256@'; CheckFile (Join-Path $files 'patch.zip') '@PAYLOAD_SHA256@';" ^
  "if(!$start){ Add-Type -AssemblyName System.Windows.Forms; $d=New-Object System.Windows.Forms.OpenFileDialog; $d.Title='请选择原播放器目录里的 Start.cmd'; $d.Filter='播放器启动文件 (Start.cmd)|Start.cmd'; $d.FileName='Start.cmd'; $d.RestoreDirectory=$true; if(Test-Path -LiteralPath 'D:\SmartDisplay-Player\Start.cmd'){ $d.InitialDirectory='D:\SmartDisplay-Player' }; if($d.ShowDialog() -ne 'OK'){ Write-Host '已取消。'; exit 0 }; $start=$d.FileName; $d.Dispose() };" ^
  "if([IO.Path]::GetFileName($start) -ne 'Start.cmd' -or !(Test-Path -LiteralPath $start -PathType Leaf)){ throw '请选择原播放器目录里的 Start.cmd。' };" ^
  "$python=Join-Path ([IO.Path]::GetDirectoryName($start)) 'runtime\python.exe'; CheckFile $python '@PYTHON_SHA256@';" ^
  "& $python -B -X utf8 $worker $start; exit $LASTEXITCODE" ^
  "} catch { Write-Host $_.Exception.Message -ForegroundColor Red; exit 1 }"
set "result=%errorlevel%"
if not "%result%"=="0" echo 离线更新未完成。请保留原播放器及已有备份，按上方提示检查。
if not defined DISPLAY_UPDATE_TEST pause
exit /b %result%
