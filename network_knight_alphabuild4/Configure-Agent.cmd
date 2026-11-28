@echo off
setlocal
cd /d "%~dp0"
py -3 agent\knight_agent.py --configure
if errorlevel 1 pause
