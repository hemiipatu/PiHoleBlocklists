#!/usr/bin/env bash
# Replaces the master branch with one commit: the newest lists, and the files that older addresses lead to.
set -euo pipefail

SIZE_LIMIT=$((95 * 1000 * 1000))  # GitHub refuses files over 100 MB

FOLDER=$(mktemp -d)
trap 'rm -rf -- "$FOLDER"' EXIT
mkdir "$FOLDER/blocklists"
cp dist/lists/*.txt dist/categories/*.txt "$FOLDER/blocklists/"
cp -R setup.sh whitelist.txt README.md LICENSE docs "$FOLDER/"
for file in "$FOLDER"/blocklists/*.txt; do
  if [ "$(stat -c %s "$file")" -gt "$SIZE_LIMIT" ]; then
    echo "::warning::${file##*/} is too big for the master branch, so it is only in the release."
    rm -- "$file"
  fi
done

# A separate index, so the checkout itself isn't touched
export GIT_INDEX_FILE="$FOLDER/.index"
git --work-tree="$FOLDER" add --all --force -- . ':!.index' ':!.index.lock'
TREE=$(git write-tree)
COMMIT=$(git -c user.name="GitHub Action" -c user.email="action@github.com" commit-tree "$TREE" -m "Lists of $VERSION")
git push --force origin "$COMMIT:refs/heads/master"
