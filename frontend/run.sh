#!/bin/sh
# Needs the containers rw-angular, rw-gin and rw-nitro (see up.sh).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$here/../runs"
docker run --rm --network container:rw-angular -v "$here:/frontend:ro" -v "$here/../runs:/out" \
  -e OUT="${1:-frontend-raw.json}" -v capcov-rw-pw:/work -w /work mcr.microsoft.com/playwright:v1.65.1-noble \
  sh -c '[ -d node_modules/playwright ] || npm install --no-save --silent playwright@1.65.1; cp /frontend/record.mjs . && node record.mjs'
