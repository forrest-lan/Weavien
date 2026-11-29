@echo off
setlocal EnableExtensions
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
echo Using Python: %PY%
"%PY%" -c "import send2trash,struct,PyInstaller,webview,docx,reportlab,cairosvg,markitdown; from llama_cpp import Llama; assert struct.calcsize('P')==8, '64-bit Python required'"
if errorlevel 1 goto :failed
"%PY%" -m PyInstaller --clean --noconfirm Weavien.spec
if errorlevel 1 goto :failed
for %%F in (README.md README.zh-CN.md LICENSE THIRD_PARTY_NOTICES.md) do (
 copy /y "%%F" "dist\Weavien\%%F" >nul
 if errorlevel 1 goto :failed
)
"%PY%" tools\verify_windows_bundle.py dist\Weavien
if errorlevel 1 goto :failed
"%PY%" tools\package_windows_release.py dist\Weavien release
if errorlevel 1 goto :failed
echo Build complete. Windows GUI and real GGUF tests remain required.
pause
exit /b 0
:failed
echo Build stopped. See errors above.
pause
exit /b 1
