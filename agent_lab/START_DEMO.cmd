@echo off
setlocal
cd /d "%~dp0"
python -B -X utf8 agent.py demo
pause
