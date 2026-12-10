#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

PY_EXE="${PY_EXE:-}"
if [[ -z "$PY_EXE" ]]; then
  for cand in \
    "./venv/bin/python" \
    "./.venv/bin/python" \
    "../venv/bin/python" \
    "../.venv/bin/python" \
    "../ComfyUI/venv/bin/python" \
    "../ComfyUI/.venv/bin/python" \
    "$HOME/Documents/ComfyUI/.venv/bin/python" \
    "$HOME/Documents/ComfyUI/venv/bin/python" \
    "$HOME/ComfyUI/venv/bin/python" \
    "$HOME/ComfyUI/.venv/bin/python" \
    "$HOME/Library/Application Support/ComfyUI/.venv/bin/python"; do
    if [[ -x "$cand" ]]; then
      PY_EXE="$cand"
      break
    fi
  done
  if [[ -z "$PY_EXE" ]]; then
    PY_EXE="python3"
  fi
fi

# Pass through CLI flags like --doctor / --write-config directly without launching browser
for arg in "$@"; do
  if [[ "$arg" == "--doctor" || "$arg" == "--write-config" || "$arg" == "-h" || "$arg" == "--help" ]]; then
    exec "$PY_EXE" "./Qwen_Prompt_Helper.py" "$@"
  fi
done

if ! "$PY_EXE" -c "import PIL, numpy" 2>/dev/null; then
  echo "[Anime Prompt Studio] Warning: ${PY_EXE} is missing Pillow or NumPy."
  echo "  Recommended on macOS (avoids Homebrew PEP 668 error):"
  echo "    python3 -m venv .venv && ./.venv/bin/pip install -r requirements.txt"
  echo "  Or point PY_EXE to your ComfyUI Python:"
  echo "    PY_EXE=\"/path/to/ComfyUI/.venv/bin/python\" bash start_studio.sh"
fi

PORT="$("$PY_EXE" -c 'import json,os; p=next((x for x in ("config/studio_config.json","studio_config.json") if os.path.isfile(x)), ""); print(json.load(open(p)).get("port",8199) if p else 8199)' 2>/dev/null || echo 8199)"
URL="http://127.0.0.1:${PORT}/workbench.html"
echo "[Anime Prompt Studio] Starting on ${URL} using ${PY_EXE}"

if [[ "${STUDIO_APP_MODE:-0}" == "1" ]] && [[ -x "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ]]; then
  (sleep 2 && "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --app="$URL" >/dev/null 2>&1 || true) &
else
  (sleep 2 && (open "$URL" 2>/dev/null || xdg-open "$URL" 2>/dev/null || true)) &
fi

exec "$PY_EXE" "./Qwen_Prompt_Helper.py" "$@"
