@echo off
REM ── Remove the Email Notifier from Windows startup ──
set "LAUNCHER=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\EmailNotifier.vbs"

if exist "%LAUNCHER%" (
    del "%LAUNCHER%"
    echo Removed from startup.
) else (
    echo Nothing to remove — startup launcher not found.
)
pause
