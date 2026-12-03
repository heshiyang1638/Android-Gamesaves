@echo off
setlocal
chcp 65001 >nul
set "PY=D:\Programs\miniconda3\envs\py312\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" "%~dp0main.py"
if errorlevel 1 pause
