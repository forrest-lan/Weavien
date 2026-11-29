@echo off
setlocal
cd /d "%~dp0"
set "PY=python"
if defined WEAVIEN_BUILD_PYTHON set "PY=%WEAVIEN_BUILD_PYTHON%"
if defined WEAVIEN_BUILD_PYTHON goto :python_selected
if exist "%~dp0.venv-build\Scripts\python.exe" (
    set "PY=%~dp0.venv-build\Scripts\python.exe"
    goto :python_selected
)
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
:python_selected
"%PY%" app.py --transport bridge --no-debug
if errorlevel 1 pause
