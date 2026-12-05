#!/bin/bash
# Schreibt die Python-Pakete eines gebauten Images nach deploy/python-pakete.txt (BO-21).
# Der Bau nutzt die Datei als Vorgabe (constraints): Ein Python-Paket, das zwischen zwei Bauten neu
# erscheint, ändert das Image dann nicht. Angehoben wird nur mit neuen Apps (nächtlicher Lauf, PYTHON_STAND=frei).
# Aufruf: scripts/python_stand.sh <Image>
set -euo pipefail
cd "$(dirname "$0")/.."
BILD=${1:?Image fehlt}
APPS=$(python3 -c 'import json; print("|".join(a["name"] for a in json.load(open("deploy/apps.json"))))')
{
  echo "# Python-Pakete des Images, erzeugt mit scripts/python_stand.sh. Nicht von Hand ändern."
  docker run --rm --entrypoint bash "$BILD" -c 'cd /home/frappe/frappe-bench && env/bin/python -m pip freeze --all 2>/dev/null' \
    | grep -v -E "^-e |^#| @ " \
    | grep -v -i -E "^(${APPS}|frappe_sipgate|frappe_passkeys|tc_backoffice|pip|setuptools|wheel)==" \
    | LC_ALL=C sort -f
} > deploy/python-pakete.txt
echo "deploy/python-pakete.txt: $(grep -vc '^#' deploy/python-pakete.txt) Pakete"
