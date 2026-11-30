#!/bin/sh
# Build variants of the Go backend (a fix and two planted bugs on top of it),
# then run the RealWorld Hurl suite and the capcov model against each.
set -eu
here=$(cd "$(dirname "$0")" && pwd); cd "$here"
src=vendor/golang-gin-realworld-example-app
python3 - "$src" runs/variants <<'PY'
import shutil, sys
from pathlib import Path
src, out = Path(sys.argv[1]), Path(sys.argv[2])
FIX = ("func (article ArticleModel) isFavoriteBy(user ArticleUserModel) bool {\n",
       "func (article ArticleModel) isFavoriteBy(user ArticleUserModel) bool {\n"
       "\tif user.ID == 0 {\n\t\treturn false\n\t}\n")
VARIANTS = {
    "fixed": [FIX],
    # favoriting twice records two favorites
    "double-favorite": [FIX, ("err := db.FirstOrCreate(&favorite, &FavoriteModel{",
                              "favorite = FavoriteModel{}\n\terr := db.Create(&FavoriteModel{")],
    # unfavoriting removes everybody's favorite
    "unfavorite-all": [FIX, ('db.Where("favorite_id = ? AND favorite_by_id = ?", article.ID, user.ID)',
                             'db.Where("favorite_id = ? AND ? > 0", article.ID, user.ID)')],
}
for name, edits in VARIANTS.items():
    target = out / name
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(src, target, ignore=shutil.ignore_patterns(".git"))
    path = target / "articles/models.go"
    text = path.read_text()
    for old, new in edits:
        assert text.count(old) == 1, (name, old)
        text = text.replace(old, new)
    if name == "double-favorite":
        text = text.replace("var favorite FavoriteModel\n\tfavorite = FavoriteModel{}\n\terr", "err")
    path.write_text(text)
PY
port=18090
for name in fixed double-favorite unfavorite-all; do
  port=$((port + 1))
  docker rm -f "rw-$name" >/dev/null 2>&1 || true
  docker run -d --name "rw-$name" -p "127.0.0.1:$port:8080" -v "$here/runs/variants/$name:/src:ro" \
    golang:1.24-bookworm sh -c 'cp -r /src /app && cd /app && mkdir -p data && go run hello.go' >/dev/null
  tries=0
  until curl -sf -m 3 "http://127.0.0.1:$port/api/tags" >/dev/null; do
    tries=$((tries + 1)); [ $tries -lt 90 ] || { docker logs --tail 20 "rw-$name"; exit 1; }
    perl -e 'select(undef,undef,undef,4)'
  done
  suite=pass
  nix shell nixpkgs#hurl -c hurl --test --jobs 1 --continue-on-error --variable "host=http://127.0.0.1:$port" \
    --variable "uid=v$port$$" vendor/realworld/specs/api/hurl/*.hurl >"runs/hurl-$name.log" 2>&1 || suite=FAIL
  rc=0; favorites/run.sh "http://127.0.0.1:$port" "$name" >/dev/null 2>&1 || rc=$?
  echo "== $name: hurl=$suite capcov_exit=$rc $(grep -E 'Succeeded files' "runs/hurl-$name.log")"
  python3 favorites/report.py "runs/$name.json" | grep -E '^harness|MISMATCH'
  docker rm -f "rw-$name" >/dev/null
done
