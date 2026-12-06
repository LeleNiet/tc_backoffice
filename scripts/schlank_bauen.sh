#!/bin/bash
# Schlanker Bau ohne GitHub-Prüfminuten: vorhandenes Produktions-Image plus die eigene App auf HEAD.
# Aufruf aus dem Repository:  scripts/schlank_bauen.sh <Grund-Image>
#   TC_BAU_SSH="ssh <Server>"  baut auf dem Server (Kontext per git archive über ssh, keine Dateien dort)
# Ausgabe: Name des neuen Images (tc-backoffice:schlank-<commit>), danach scripts/ausrollen.sh damit.
set -euo pipefail
cd "$(dirname "$0")/.."
BASIS=${1:?Grund-Image fehlt}
git diff --quiet HEAD -- tc_backoffice deploy || { echo "Ungespeicherte Änderungen in tc_backoffice oder deploy" >&2; exit 1; }
COMMIT=$(git rev-parse HEAD)
TAG=tc-backoffice:schlank-${COMMIT:0:12}
BAU=(docker build -q -f deploy/Containerfile.schlank --build-arg "BASIS=$BASIS" --build-arg "TC_COMMIT=$COMMIT" -t "$TAG" -)
if [ -n "${TC_BAU_SSH:-}" ]; then
  # shellcheck disable=SC2086  # TC_BAU_SSH ist ein Befehl mit Angaben
  git archive HEAD tc_backoffice deploy/apps.json deploy/Containerfile.schlank | $TC_BAU_SSH "$(printf '%q ' "${BAU[@]}")" >&2
else
  git archive HEAD tc_backoffice deploy/apps.json deploy/Containerfile.schlank | "${BAU[@]}" >&2
fi
echo "$TAG"
