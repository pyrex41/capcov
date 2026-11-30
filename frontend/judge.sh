#!/bin/sh
set -eu
here=$(cd "$(dirname "$0")" && pwd)
python3 "$here/make_models.py"
cd "${CAPCOV:-$here/../../capcov-fork}"
nix develop .#shen --no-write-lock-file -c env CAPCOV_SHEN_REQUIRED=1 PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 \
  python "$here/judge.py" "$here/../runs/${1:-frontend-raw.json}"
