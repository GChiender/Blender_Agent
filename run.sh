#!/usr/bin/env bash
set -euo pipefail
root="$(dirname "$(readlink -f "$0")")"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
if [[ -z "${COMFYUI_DIR:-}" ]]; then
  for dir in "$root/ComfyUI" "$root/../ComfyUI" "$root/../museum/tools/ComfyUI-0.49.0"; do
    if [[ -f "$dir/main.py" ]]; then
      export COMFYUI_DIR="$dir"
      break
    fi
  done
fi
if [[ -z "${BLENDER_AGENT_PYTHON:-}" ]]; then
  for py in "$root/.venv/bin/python" "${COMFYUI_DIR:-$root/ComfyUI}/.venv/bin/python" "$root/../museum/.video/bin/python"; do
    if [[ -x "$py" ]]; then
      BLENDER_AGENT_PYTHON="$py"
      break
    fi
  done
fi
exec "${BLENDER_AGENT_PYTHON:-python3}" -Bs "$root/bridge.py" "$@"
