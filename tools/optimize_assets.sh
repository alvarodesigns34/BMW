#!/usr/bin/env bash
# Compress the raw Blender exports for the web: meshopt geometry compression,
# WebP textures (max 1024 px), pruning/dedup. The bike keeps its articulated
# node hierarchy (no flatten / join / simplify), the circuit is flattened and
# joined to minimise draw calls while keeping GPU instancing.
set -euo pipefail
cd "$(dirname "$0")/.."
RAW=build/raw
OUT=web/assets
GT="npx --no-install gltf-transform"

$GT optimize "$RAW/bike.glb" "$OUT/bike.glb" \
  --compress meshopt --texture-compress webp --texture-size 1024 \
  --flatten false --join false --simplify false --palette false --instance false

# low-detail LOD of the bike for distant (TV camera) views: same rig, ~20 % of the triangles
$GT optimize "$RAW/bike.glb" "$OUT/bike_lod.glb" \
  --compress meshopt --texture-compress webp --texture-size 256 \
  --flatten false --join false --simplify true --simplify-ratio 0.2 --simplify-error 0.002 --palette false --instance false

$GT optimize "$RAW/circuit.glb" "$OUT/circuit.glb" \
  --compress meshopt --texture-compress webp --texture-size 1024 \
  --flatten true --join true --join-named false --simplify false --palette false --instance true

ls -la "$OUT"
