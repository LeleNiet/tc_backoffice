#!/bin/bash
# Aktualisierungstest (BO-21): Ein neues Image wird erst übernommen, wenn es auf einer Kopie der Site grün ist.
# Aufruf: scripts/aktualisierungstest.sh <altes Image> <neues Image> [Sicherungsordner]
#   Ohne Sicherungsordner (CI): frische Site auf dem alten Image mit Einrichtung und Beispieldaten.
#   Mit Sicherungsordner: Daten des Vortags aus der Sicherung von test-office (*-database.sql.gz,
#   *-files.tar, *-private-files.tar) werden auf dem alten Image eingespielt.
# Danach: Wechsel auf das neue Image, bench migrate, alle Tests von tc_backoffice, Rauchtest (schreibend).
# Läuft als eigenes Compose-Projekt mit eigenen Datenträgern; die Entwicklungsumgebung bleibt unberührt.
# Ergebnis: Ausgang 0 bei Grün, sonst 1; eine Zeile in $TC_BERICHT (grün / rot: <Schritt>).
set -Eeuo pipefail
cd "$(dirname "$0")/.."
ALT=${1:?altes Image fehlt}
NEU=${2:?neues Image fehlt}
SICHERUNG=${3:-}
export COMPOSE_PROJECT_NAME=${TC_PROJEKT:-tc-aktualisierung}
export TC_PORT=${TC_PORT:-8090}
export TC_DB_ROOT_PASSWORD=${TC_DB_ROOT_PASSWORD:-admin}
ADMIN_PASSWORD=${ADMIN_PASSWORD:-admin}
# shellcheck source=lib_betrieb.sh
source scripts/lib_betrieb.sh
BERICHT=${TC_BERICHT:-.local/aktualisierung.txt}
mkdir -p "$(dirname "$BERICHT")"
schritt="Start"

aufraeumen() { [ -n "${TC_BEHALTEN:-}" ] || dc down --volumes --remove-orphans >/dev/null 2>&1 || true; }
rot() {
  trap - ERR
  log "ROT im Schritt: $schritt"
  echo "rot: $schritt" > "$BERICHT"
  dc logs --tail 60 backend >&2 || true
  aufraeumen
  exit 1
}
trap rot ERR

schritt="Umgebung mit altem Image"; log "$schritt: $ALT"
dc down --volumes --remove-orphans >/dev/null 2>&1 || true
starten "$ALT"

schritt="Site anlegen"; log "$schritt"
dc exec -T backend bench new-site "$TC_SITE" --mariadb-user-host-login-scope='%' \
  --db-root-username=root --db-root-password="$TC_DB_ROOT_PASSWORD" \
  --admin-password="$ADMIN_PASSWORD" --set-default
if [ -n "$SICHERUNG" ]; then
  schritt="Sicherung des Vortags einspielen"; log "$schritt: $SICHERUNG"
  dc cp "$SICHERUNG/." backend:/tmp/sicherung
  dc exec -T backend bash -c 'set -e; d=/tmp/sicherung
    bench --site "$0" restore "$(ls "$d"/*-database.sql.gz | head -1)" \
      --with-public-files "$(ls "$d"/*-files.tar | grep -v private-files | head -1)" \
      --with-private-files "$(ls "$d"/*-private-files.tar | head -1)" \
      --db-root-username root --db-root-password "$1" --force' "$TC_SITE" "$TC_DB_ROOT_PASSWORD"
  bench_site set-admin-password "$ADMIN_PASSWORD"
else
  schritt="Apps installieren und einrichten (altes Image)"; log "$schritt"
  dc exec -T backend bash -c 'set -e; for app in $(jq -r ".[1:][].name" apps.json) tc_backoffice; do
      bench --site "$0" list-apps | grep -q "^$app " || bench --site "$0" install-app "$app"; done' "$TC_SITE"
  bench_site execute tc_backoffice.einrichtung.einrichten
  schritt="Beispieldaten anlegen"; log "$schritt"
  bench_site execute tc_backoffice.betrieb.rauchtest.beispieldaten
fi

schritt="Wechsel auf neues Image"; log "$schritt: $NEU"
starten "$NEU"
schritt="bench migrate"; log "$schritt"
bench_site migrate
schritt="Einrichtung auf neuem Stand"; log "$schritt"
bench_site execute tc_backoffice.einrichtung.einrichten
schritt="Tests von tc_backoffice"; log "$schritt"
bench_site set-config allow_tests 1
bench_site run-tests --app tc_backoffice
schritt="Rauchtest"; log "$schritt"
TC_RAUCHTEST_BENUTZER=Administrator TC_RAUCHTEST_PASSWORT=$ADMIN_PASSWORD rauchtest 1

trap - ERR
echo "grün" > "$BERICHT"
log "GRÜN: $NEU besteht den Aktualisierungstest"
aufraeumen
