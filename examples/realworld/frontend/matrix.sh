#!/bin/sh
# usage: matrix.sh NAME=ANGULAR_DIR ...   record and judge each Angular variant.
# Backends and a first Angular must already be up (../up.sh).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
for pair in "$@"; do
  name=${pair%%=*}; dir=$(cd "${pair#*=}" && pwd)
  docker rm -f rw-angular >/dev/null
  docker run -d --name rw-angular --network rwnet -v "$dir:/src:ro" node:22-bookworm \
    sh -c 'cp -r /src /app && cd /app && npm install -g bun@1 >/dev/null 2>&1 && bun install --frozen-lockfile --ignore-scripts && npx ng serve --host 0.0.0.0 --port 4200' >/dev/null
  tries=0
  until docker exec rw-angular curl -sf -m 3 -o /dev/null http://localhost:4200/ 2>/dev/null; do
    tries=$((tries + 1)); [ $tries -lt 100 ] || { echo "not ready: $name"; exit 1; }
    perl -e 'select(undef,undef,undef,5)'
  done
  "$here/run.sh" "$name.json" > "$here/../runs/record-$name.log"
  grep -E 'ERROR' "$here/../runs/record-$name.log" || true
  echo "######## $name"
  "$here/judge.sh" "$name.json"
done
