@echo off
setlocal
cd /d "%~dp0"
py -3 tools\manage_fleet.py all --enable
pause
