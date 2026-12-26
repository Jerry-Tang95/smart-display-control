@echo off
setlocal
cd /d "%~dp0"
"%~dp0runtime\python.exe" -B "%~dp0launcher.py" start %*
if errorlevel 1 (
  echo See the deployment guide and data\startup.log.
  pause
  exit /b 1
)
