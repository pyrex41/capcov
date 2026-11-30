#!/bin/sh
# usage: up.sh [angular source directory]   (default: vendor/angular-realworld-example-app)
# Starts both backends and the Angular dev server on the "rwnet" Docker network.
# Remove the containers first: docker rm -f rw-gin rw-nitro rw-angular
set -eu
here=$(cd "$(dirname "$0")" && pwd)
angular=${1:-$here/vendor/angular-realworld-example-app}
docker network inspect rwnet >/dev/null 2>&1 || docker network create rwnet >/dev/null
docker run -d --name rw-gin --network rwnet -p 127.0.0.1:18080:8080 -v "$here/vendor/golang-gin-realworld-example-app:/src:ro" \
  golang:1.24-bookworm sh -c 'cp -r /src /app && cd /app && mkdir -p data && go run hello.go' >/dev/null
docker run -d --name rw-nitro --network rwnet -p 127.0.0.1:13000:3000 -v "$here/vendor/nitro-prisma-zod-realworld-example-app:/src:ro" \
  oven/bun:1 sh -c 'cp -r /src /app && cd /app && bun install --frozen-lockfile && bun run prepare && bun run db:generate && bun run db:push && JWT_SECRET=$(head -c 32 /dev/urandom | base64) bun run dev -- --host 0.0.0.0' >/dev/null
docker run -d --name rw-angular --network rwnet -v "$angular:/src:ro" node:22-bookworm \
  sh -c 'cp -r /src /app && cd /app && npm install -g bun@1 >/dev/null 2>&1 && bun install --frozen-lockfile --ignore-scripts && npx ng serve --host 0.0.0.0 --port 4200' >/dev/null
for url in http://localhost:4200/ http://rw-gin:8080/api/tags http://rw-nitro:3000/api/tags; do
  tries=0
  until docker exec rw-angular curl -sf -m 3 -o /dev/null "$url" 2>/dev/null; do
    tries=$((tries + 1)); [ $tries -lt 100 ] || { echo "not ready: $url"; exit 1; }
    perl -e 'select(undef,undef,undef,5)'
  done
done
echo ready
