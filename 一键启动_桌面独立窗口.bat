@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Anime Prompt Studio (Desktop Mode)

set "PORT=8199"
for /f "usebackq delims=" %%p in (`powershell -NoProfile -Command "try { $f = if (Test-Path -LiteralPath 'config\studio_config.json') { 'config\studio_config.json' } else { 'studio_config.json' }; $c = Get-Content -Raw -Encoding UTF8 -LiteralPath $f | ConvertFrom-Json; if ($c.port) { $c.port } else { 8199 } } catch { 8199 }"`) do set "PORT=%%p"

set "PY_EXE="
if exist "%~dp0venv\Scripts\python.exe" set "PY_EXE=%~dp0venv\Scripts\python.exe"
if "%PY_EXE%"=="" if exist "%~dp0..\venv\Scripts\python.exe" set "PY_EXE=%~dp0..\venv\Scripts\python.exe"
if "%PY_EXE%"=="" if exist "%~dp0..\python_embeded\python.exe" set "PY_EXE=%~dp0..\python_embeded\python.exe"
if "%PY_EXE%"=="" set "PY_EXE=python"

if exist "%~dp0ollama\ollama.exe" (
  powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:11434/api/tags' -TimeoutSec 1; exit 0 } catch { exit 1 }"
  if errorlevel 1 (
    echo [Studio] Starting local Ollama service on 11434 ...
    if exist "%~dp0ollama_models" set "OLLAMA_MODELS=%~dp0ollama_models"
    set "OLLAMA_HOST=127.0.0.1:11434"
    start "" /min "%~dp0ollama\ollama.exe" serve
    powershell -NoProfile -Command "Start-Sleep -Seconds 2"
  )
)

rem The full health check probes model services and can time out on a healthy Studio.
powershell -NoProfile -Command "try { $r=[Net.HttpWebRequest]::Create('http://127.0.0.1:%PORT%/api/config'); $r.Proxy=$null; $r.Timeout=4000; $r.ReadWriteTimeout=4000; $resp=$r.GetResponse(); try { $reader=New-Object IO.StreamReader($resp.GetResponseStream()); $cfg=$reader.ReadToEnd() | ConvertFrom-Json; if ($cfg.studio_title -and $cfg.app_version) { exit 0 } } finally { $resp.Close() } } catch {} exit 1"
if errorlevel 1 (
  echo [Studio] Starting backend on http://127.0.0.1:%PORT% using %PY_EXE% ...
  start "" /min "%PY_EXE%" "%~dp0Qwen_Prompt_Helper.py"
  powershell -NoProfile -Command "Start-Sleep -Seconds 3"
) else (
  echo [Studio] Reusing running backend on port %PORT%
)

set "URL=http://127.0.0.1:%PORT%/workbench.html"
set "EDGE=%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
if not exist "%EDGE%" set "EDGE=%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
set "CHROME=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" set "CHROME=%LocalAppData%\Google\Chrome\Application\chrome.exe"

rem A persistent browser must not keep the installation directory locked.
pushd "%SystemRoot%"
if exist "%EDGE%" (
  start "" "%EDGE%" --app=%URL% --window-size=1600,980
) else if exist "%CHROME%" (
  start "" "%CHROME%" --app=%URL% --window-size=1600,980
) else (
  start "" %URL%
)
popd
