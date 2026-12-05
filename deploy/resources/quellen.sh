#!/bin/sh
# Holt jede App aus apps.json genau auf ihrem Commit als lokalen Zweig "fest"
# und schreibt die Liste für bench init. Aufruf: quellen.sh <apps.json> <Zielordner>
set -eu
apps="$1"; ziel="$2"
mkdir -p "$ziel"
jq -c '.[]' "$apps" | while read -r app; do
  name=$(echo "$app" | jq -r .name)
  url=$(echo "$app" | jq -r .url)
  commit=$(echo "$app" | jq -r .commit)
  git init -q "$ziel/$name"
  git -C "$ziel/$name" fetch -q --depth 1 "$url" "$commit"
  git -C "$ziel/$name" checkout -q -b fest FETCH_HEAD
  test "$(git -C "$ziel/$name" rev-parse HEAD)" = "$commit"
done
jq --arg ziel "$ziel" '[.[] | select(.name != "frappe") | {url: ("file://" + $ziel + "/" + .name), branch: "fest"}]' "$apps" > "$ziel/apps.bench.json"
