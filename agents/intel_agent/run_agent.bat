@echo off
:: ============================================================
:: ESO Intel Agent — Scheduled Runner
:: Run this file via Windows Task Scheduler.
::
:: HOW TO SET THE PYTHON PATH:
::   Open CMD and run:  where python
::   Copy the full path and paste it below as PYTHON=
:: ============================================================

set PYTHON=C:\Program Files\Python313\python.exe

:: Force UTF-8 output so Unicode chars (═ ✓ ✗ etc.) write cleanly to the log file
set PYTHONUTF8=1

:: Project root — the SPHERIA 2.0 folder
set ROOT=C:\Users\Studio\Documents\Echo Sphere One\Main\gui\extensions\SPHERIA 2.0

:: Create logs folder if it doesn't exist
if not exist "%ROOT%\logs" mkdir "%ROOT%\logs"

:: One log file per day (YYYY-MM-DD format, locale-safe via PowerShell)
for /f "delims=" %%d in ('powershell -NoProfile -Command "Get-Date -Format 'yyyy-MM-dd'"') do set TODAY=%%d
set LOGFILE=%ROOT%\logs\intel_agent_%TODAY%.log

:: Delete log files older than 7 days
forfiles /p "%ROOT%\logs" /m "intel_agent_*.log" /d -7 /c "cmd /c del @path" 2>nul

:: Write run header
echo. >> "%LOGFILE%"
echo ======================================================== >> "%LOGFILE%"
echo START  %DATE%  %TIME% >> "%LOGFILE%"
echo ======================================================== >> "%LOGFILE%"

:: Run from project root so all imports resolve correctly
cd /d "%ROOT%"
"%PYTHON%" -u agents\intel_agent\agent.py >> "%LOGFILE%" 2>&1

echo END    %DATE%  %TIME% >> "%LOGFILE%"
