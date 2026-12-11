#!/usr/bin/env bash
# Assemble the static site for GitHub Pages in _site/: the web app plus the
# Cycles renders (converted to JPEG for the in-app gallery).
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf _site
mkdir -p _site
cp -r web/. _site/
mkdir -p _site/renders
cp renders/*.jpg _site/renders/ 2>/dev/null || true
touch _site/.nojekyll
du -sh _site
