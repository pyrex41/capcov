#!/bin/sh
# Clone the pinned upstream projects into vendor/ (ignored by git).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
pin() {
  dir="$here/vendor/$1"
  if [ ! -d "$dir/.git" ]; then
    git init -q "$dir"
    git -C "$dir" remote add origin "https://github.com/realworld-apps/$1.git"
  fi
  git -C "$dir" fetch -q --depth 1 origin "$2"
  git -C "$dir" checkout -q --detach "$2"
  echo "$1 $2"
}
pin realworld 4248dbe042138a357578c15a655a38c12abba353
pin golang-gin-realworld-example-app de2be2ab883217c609a22b3872f200d9fad9cfb9
pin nitro-prisma-zod-realworld-example-app 80a168e455e78cb6f8c17f2d87af4a9ff3616b35
pin angular-realworld-example-app a7a19c511b0b25aab1d929a4c0fe6ba55aaeff5c
git -C "$here/vendor/angular-realworld-example-app" submodule update -q --init --depth 1 realworld
