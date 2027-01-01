#!/usr/bin/env bash
# Puts the last release's database in dist/. Without it every domain would look new and no dead one would be known,
# so only a repository without releases may start from nothing.
set -euo pipefail

if ! TAG=$(gh release view --json tagName --jq .tagName 2>error.txt); then
  if grep -q "release not found" error.txt; then
    echo "No release yet: starting a new database."
    rm error.txt
    exit 0
  fi
  cat error.txt
  exit 1
fi
rm error.txt
mkdir -p dist
gh release download "$TAG" --pattern domains.db.zip --dir dist --clobber
python3 -m zipfile -e dist/domains.db.zip dist
rm dist/domains.db.zip
echo "Continuing from $TAG."
