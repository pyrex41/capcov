#!/bin/sh
# usage: run.sh BASE_URL OUTPUT_NAME [CAPCOV_CHECKOUT]
set -eu
here=$(cd "$(dirname "$0")" && pwd)
capcov=${3:-$here/../../capcov-fork}
mkdir -p "$here/../runs"
python3 "$here/cases.py"
cd "$capcov"
nix develop .#shen --no-write-lock-file -c env CAPCOV_SHEN_REQUIRED=1 PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
  python -m capcov system harness --adapter-protocol 2 --timeout 60 \
  --spec "$here/favorites.ops" --input "$here/cases.json" \
  --adapter python3 "$here/adapter.py" "$1" >"$here/../runs/$2.json"
