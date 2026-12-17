@echo off
setlocal
if not "%~2"=="" (
    echo Please select only one shortcut.
    pause
    exit /b 1
)
python -B -X utf8 "%~dp0desktop_shortcut.py" "%~1"
set "status=%errorlevel%"
pause
exit /b %status%
