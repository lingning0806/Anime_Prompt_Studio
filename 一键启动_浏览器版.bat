@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Anime Prompt Studio (8199)

set "PORT=8199"
for /f "usebackq delims=" %%p in (`powershell -NoProfile -Command "try { $f = if (Test-Path -LiteralPath 'config\studio_config.json') { 'config\studio_config.json' } else { 'studio_config.json' }; $c = Get-Content -Raw -Encoding UTF8 -LiteralPath $f | ConvertFrom-Json; if ($c.port) { $c.port } else { 8199 } } catch { 8199 }"`) do set "PORT=%%p"

set "PY_EXE="
if exist "%~dp0venv\Scripts\python.exe" set "PY_EXE=%~dp0venv\Scripts\python.exe"
if "%PY_EXE%"=="" if exist "%~dp0..\venv\Scripts\python.exe" set "PY_EXE=%~dp0..\venv\Scripts\python.exe"
if "%PY_EXE%"=="" if exist "%~dp0..\python_embeded\python.exe" set "PY_EXE=%~dp0..\python_embeded\python.exe"
if "%PY_EXE%"=="" set "PY_EXE=python"

echo [Anime Prompt Studio] Python: %PY_EXE%
echo [Anime Prompt Studio] Opening http://127.0.0.1:%PORT%/workbench.html ...
pushd "%SystemRoot%"
start "" "http://127.0.0.1:%PORT%/workbench.html"
popd
"%PY_EXE%" "%~dp0Qwen_Prompt_Helper.py"
pause
