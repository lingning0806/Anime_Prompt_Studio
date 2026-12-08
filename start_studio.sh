#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

PY_EXE="${PY_EXE:-}"
if [[ -z "$PY_EXE" ]]; then
  if [[ -x "./venv/bin/python" ]]; then PY_EXE="./venv/bin/python"
  elif [[ -x "../venv/bin/python" ]]; then PY_EXE="../venv/bin/python"
  else PY_EXE="python3"
  fi
fi

PORT="$("$PY_EXE" -c 'import json,os; p="studio_config.json"; print(json.load(open(p)).get("port",8199) if os.path.isfile(p) else 8199)' 2>/dev/null || echo 8199)"
URL="http://127.0.0.1:${PORT}/workbench.html"
echo "[Anime Prompt Studio] Starting on ${URL} using ${PY_EXE}"

(sleep 2 && (open "$URL" 2>/dev/null || xdg-open "$URL" 2>/dev/null || true)) &
exec "$PY_EXE" "./Qwen_Prompt_Helper.py"
