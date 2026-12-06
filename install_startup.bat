@echo off
REM ── Make the Email Notifier start automatically at Windows login ──
REM Drops a tiny silent launcher into the user's Startup folder.
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "LAUNCHER=%STARTUP%\EmailNotifier.vbs"

>  "%LAUNCHER%" echo Set shell = CreateObject("WScript.Shell")
>> "%LAUNCHER%" echo shell.CurrentDirectory = "%~dp0."
>> "%LAUNCHER%" echo shell.Run "pythonw.exe main.py", 0, False

echo.
echo  Installed: %LAUNCHER%
echo  The Email Notifier will now start silently every time you log in.
echo  Run uninstall_startup.bat to remove it.
echo.
pause
