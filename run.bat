@echo off
setlocal
chcp 65001 >nul

rem 解释器查找顺序：
rem   1. 本机 python_path.txt（不入库，放你自己的解释器绝对路径）
rem   2. 环境变量 PYTHON_EXE
rem   3. PATH 里的 python
set "PY="
if exist "%~dp0python_path.txt" set /p PY=<"%~dp0python_path.txt"
if not defined PY if defined PYTHON_EXE set "PY=%PYTHON_EXE%"
if not defined PY set "PY=python"

"%PY%" "%~dp0main.py"
if errorlevel 1 pause
