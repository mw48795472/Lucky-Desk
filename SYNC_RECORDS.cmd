@echo off
setlocal
cd /d "%~dp0"
python -X utf8 pc_worker.py --sync-only
pause
