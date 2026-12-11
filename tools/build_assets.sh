#!/usr/bin/env bash
# Full asset pipeline: textures -> Blender models -> glTF export -> web optimisation.
# Requires the `bpy` Python module (pip install bpy) in $BPY_PYTHON (default: python3).
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${BPY_PYTHON:-python3}"
$PY blender/lib/textures.py
$PY blender/export/export_web.py all
bash tools/optimize_assets.sh
