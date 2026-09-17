#!/usr/bin/env bash
# Render the skyline, creating the virtualenv on first run.
#   ./run.sh                          # hero still into renders/
#   ./run.sh --preview                # fast, small, noisy
#   ./run.sh --turntable 120          # plus a 360 orbit
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="${SKYLINE_VENV:-$HERE/.venv}"

find_python() {
  for candidate in python3.11 python3 python; do
    if command -v "$candidate" >/dev/null 2>&1 &&
       "$candidate" -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3, 11) else 1)'; then
      echo "$candidate"
      return 0
    fi
  done
  echo "bpy 4.5 requires CPython 3.11; none found on PATH." >&2
  return 1
}

if [ ! -x "$VENV/bin/python" ]; then
  PYTHON="$(find_python)"
  echo "creating $VENV with $PYTHON"
  "$PYTHON" -m venv "$VENV"
  "$VENV/bin/pip" install --quiet --upgrade pip
  "$VENV/bin/pip" install --quiet -r "$HERE/requirements.txt"
fi

exec "$VENV/bin/python" "$HERE/src/skyline.py" "$@"
