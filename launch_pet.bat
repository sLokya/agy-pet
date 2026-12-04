@echo off
setlocal
set "VENV_PY=%~dp0.venv\Scripts\pythonw.exe"
if exist "%VENV_PY%" (
    start "" "%VENV_PY%" "%~dp0main.py"
) else (
    start "" pythonw "%~dp0main.py"
)
