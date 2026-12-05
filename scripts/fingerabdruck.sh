#!/bin/bash
# Fingerabdruck eines Images (BO-21, „Image baut zweimal gleich“): Prüfsumme über alles, was das Verhalten
# bestimmt: Commits der Apps, installierte Python-Pakete, Quellen und gebaute Oberflächen der Apps.
# Nicht enthalten sind Zeitstempel und erzeugter Bytecode (*.pyc), die sich bei jedem Bau ändern.
# Aufruf: scripts/fingerabdruck.sh <Image>   Ausgabe: Prüfsumme und Teilsummen
set -euo pipefail
BILD=${1:?Image fehlt}
docker run --rm --entrypoint bash "$BILD" -c '
  set -euo pipefail
  cd /home/frappe/frappe-bench
  teil() { printf "%-14s %s\n" "$1" "$(sha256sum | cut -c1-16)"; }
  jq -S . app-revisions.json | teil revisionen
  env/bin/python -m pip freeze --all 2>/dev/null | grep -v "^-e\|@ file://" | sort | teil python-pakete
  find apps -type f ! -name "*.pyc" ! -path "*/__pycache__/*" ! -path "*/node_modules/*" -print0 \
    | LC_ALL=C sort -z | xargs -0 sha256sum | teil quellen
  find -L assets -type f -print0 2>/dev/null | LC_ALL=C sort -z | xargs -0 sha256sum | teil oberflaechen
  cat sites/apps.txt | teil apps.txt
' | tee /tmp/fingerabdruck.$$
echo "gesamt         $(sha256sum < /tmp/fingerabdruck.$$ | cut -c1-16)"
rm -f /tmp/fingerabdruck.$$
