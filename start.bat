@echo off
chcp 65001 >nul
rem Thymos: one command on Windows. Makes .venv once, installs requirements when they change, starts Studio
rem (Studio starts the core). Close this window to stop both.
cd /d "%~dp0"
set PYTHONUTF8=1

set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>nul && set "PY=python"
if not defined PY goto nopython

if exist ".venv\Scripts\python.exe" goto venv_ok
echo Создаю окружение .venv...
%PY% -m venv .venv
if errorlevel 1 goto novenv
:venv_ok

.venv\Scripts\python.exe -c "import os, sys; sys.exit(0 if os.path.exists('.venv/.installed') and os.path.getmtime('.venv/.installed') >= os.path.getmtime('requirements.txt') else 1)"
if not errorlevel 1 goto deps_ok
echo Ставлю пакеты (numpy, fastembed), один раз...
.venv\Scripts\python.exe -m pip install -q --upgrade pip
.venv\Scripts\python.exe -m pip install -q -r requirements.txt
if errorlevel 1 goto nodeps
type nul > .venv\.installed
:deps_ok

if not exist "core\config.json" copy /y "core\config.example.json" "core\config.json" >nul
echo Открой http://127.0.0.1:7860
.venv\Scripts\python.exe studio\ui.py
pause
exit /b 0

:nopython
echo Нужен Python 3.12 или новее: https://www.python.org/downloads/ (при установке отметь "Add python.exe to PATH").
pause
exit /b 1
:novenv
echo Не получилось создать .venv.
pause
exit /b 1
:nodeps
echo Не получилось поставить пакеты: проверь интернет и запусти ещё раз.
pause
exit /b 1
