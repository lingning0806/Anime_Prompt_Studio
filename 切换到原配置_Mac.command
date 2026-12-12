#!/bin/zsh
set -eu
app="${0:A:h}"
if [[ ! -f "$app/studio_mac.py" && -f "$app/Studio/studio_mac.py" ]]; then
  app="$app/Studio"
fi
cd "$app"
python="${PY_EXE:-}"
if [[ -z "$python" ]]; then
  for candidate in .venv/bin/python venv/bin/python ../.venv/bin/python ../venv/bin/python; do
    if [[ -x "$candidate" ]]; then
      python="$candidate"
      break
    fi
  done
fi
exec "${python:-python3}" -IB ./studio_mac.py original "$@"
