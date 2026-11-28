@echo off
setlocal
cd /d "%~dp0"
py -3 agent\knight_agent.py %*
if errorlevel 1 pause
