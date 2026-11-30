#!/bin/sh
# Build the patched Angular copies, runs/angular-fixed and runs/angular-refetch.
# Existing copies are left alone: remove them yourself to rebuild.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
src="$here/vendor/angular-realworld-example-app"
mkdir -p "$here/runs"
build() {
  out="$here/runs/$1"; shift
  if [ -e "$out" ]; then echo "exists: $out"; return; fi
  # patch a temporary copy, so a failure leaves nothing that looks built
  tmp=$(mktemp -d "$here/runs/building.XXXXXX")
  cp -R "$src/." "$tmp"
  for p in "$@"; do patch -s -d "$tmp" -p1 < "$here/frontend/$p"; done
  mv "$tmp" "$out"
  echo "built: $out"
}
build angular-fixed angular-fix.patch
build angular-refetch angular-fix.patch angular-refetch.patch
