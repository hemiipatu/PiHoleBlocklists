#!/usr/bin/env bash
# Publishes dist/ as release $VERSION, updates the "latest" alias and removes old releases.
set -euo pipefail

KEEP_RELEASES=30

python3 -m zipfile -c dist/domains.db.zip dist/domains.db
FILES=(dist/lists/*.txt whitelist.txt)

# The changes since the last release, grouped by Conventional Commit type like my other projects' releases
PREVIOUS=$(git tag --list 'v*' --sort=-v:refname | grep -vx "$VERSION" | head -n 1 || true)
CHANGES=$(git log "${PREVIOUS:+$PREVIOUS..}HEAD" --format='- %s (%h)')
TYPES="feat|fix|perf|style|docs|test|build|ci|chore|refactor|init"
section() {
  local lines
  lines=$(grep -E "$2" <<<"$CHANGES" || true)
  if [ -n "$lines" ]; then printf '### %s\n\n%s\n\n' "$1" "$lines"; fi
}
{
  section "✨ Features" '^- feat[(:!]'
  section "🐛 Fixes" '^- fix[(:!]'
  section "⚡ Performance" '^- perf[(:!]'
  section "📝 Docs" '^- docs[(:!]'
  section "🛠️ Build & CI" '^- (style|test|build|ci|chore|refactor|init)[(:!]'
  OTHER=$(grep -vE "^- ($TYPES)[(:!]" <<<"$CHANGES" || true)
  if [ -n "$OTHER" ]; then printf '### %s\n\n%s\n\n' "📦 Other changes" "$OTHER"; fi
} >> dist/release_notes.md

# Running a failed run again uses the same version
if gh release view "$VERSION" >/dev/null 2>&1; then
  gh release delete "$VERSION" --cleanup-tag --yes
fi
gh release create "$VERSION" "${FILES[@]}" dist/domains.db.zip --target "$GITHUB_SHA" \
  --title "Release $VERSION" --notes-file dist/release_notes.md --latest

# KEEP THIS: setup.sh from 2026-09-13 to 2026-10-28 configured Pi-hole with releases/download/latest/<tier>.txt.
# Its files are replaced every time, so immutable releases must stay off for this repository.
if ! gh release view latest >/dev/null 2>&1; then
  gh release create latest --target "$GITHUB_SHA" --title "Latest" --notes "" --latest=false
fi
gh release upload latest "${FILES[@]}" --clobber
gh release edit latest --title "Latest Release ($VERSION)" --notes-file dist/release_notes.md --latest=false

gh release list --limit 1000 --json tagName,createdAt \
  --jq "[.[] | select(.tagName | startswith(\"v\"))] | sort_by(.createdAt) | reverse | .[$KEEP_RELEASES:][].tagName" |
  while read -r old; do
    gh release delete "$old" --cleanup-tag --yes
  done
