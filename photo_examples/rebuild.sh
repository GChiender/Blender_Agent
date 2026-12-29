#!/usr/bin/env bash
# Compatibility entry point. A custom Python can provide NumPy and Pillow.
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")/.." && pwd -P)
exec "${PHOTO_PYTHON:-/usr/bin/python3}" -B "$root/rebuild_study.py" "$@"
