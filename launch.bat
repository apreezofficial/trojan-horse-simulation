@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python run.py
) else (
  py -3 run.py
)
if errorlevel 1 (
  echo Launch failed. Install Python 3.12 or later with Tcl/Tk support, then retry.
  pause
)
