#!/bin/bash
# Auslieferung eines Images mit Sicherung und Rücksprung (BO-21). Läuft dort, wo die Site läuft.
# Aufruf: scripts/ausrollen.sh <neues Image> [--schreiben] [--ruecksprung-ueben]
#   --schreiben          Rauchtest legt Rechnung und Ticket an (nur Testumgebung; Produktion liest nur)
#   --ruecksprung-ueben  liefert aus, wertet den Rauchtest danach als rot und springt zurück (Übung)
# Ablauf: Wartungsmodus, Sicherung von Datenbank und Dateien, neues Image, bench migrate, Rauchtest.
# Bei Fehler: altes Image; hat bench migrate begonnen, zusätzlich die Sicherung von unmittelbar davor,
# denn das alte Image kann eine umgestellte Datenbank nicht lesen. Danach Meldung in Raven, Ausgang 1.
# Umgebung: TC_COMPOSE, TC_SITE (siehe lib_betrieb.sh), TC_DB_ROOT_PASSWORD (aus dem Geheimnisspeicher),
# TC_IMAGE_DATEI: hier steht danach das laufende Image (TC_IMAGE=…) für Compose und Neustarts.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=lib_betrieb.sh
source scripts/lib_betrieb.sh
NEU=${1:?neues Image fehlt}
shift
SCHREIBEN=0
UEBEN=0
for a in "$@"; do
  case $a in
    --schreiben) SCHREIBEN=1 ;;
    --ruecksprung-ueben) UEBEN=1 ;;
    *) echo "unbekannte Angabe: $a" >&2; exit 2 ;;
  esac
done
: "${TC_DB_ROOT_PASSWORD:?TC_DB_ROOT_PASSWORD fehlt (für das Einspielen der Sicherung)}"
IMAGE_DATEI=${TC_IMAGE_DATEI:-.local/tc-image.env}
ALT=$(aktuelles_image)
[ -n "$ALT" ] || { echo "Keine laufende Umgebung gefunden" >&2; exit 1; }
if [ "$ALT" = "$NEU" ]; then log "Image $NEU läuft bereits"; exit 0; fi
STAND=$(TZ=Europe/Berlin date +%Y%m%d-%H%M%S)
# Nicht unter private/backups: Frappe räumt dort Dateien auf und bricht an Unterordnern ab.
ABLAGE=/home/frappe/frappe-bench/sites/$TC_SITE/private/vor-ausrollen
ORDNER=$ABLAGE/$STAND
BEHALTEN=${TC_SICHERUNGEN_BEHALTEN:-3}
migriert=0
schritt="Start"

festhalten() { mkdir -p "$(dirname "$IMAGE_DATEI")"; echo "TC_IMAGE=$1" > "$IMAGE_DATEI"; }

ruecksprung() {
  trap - ERR
  local grund=$1
  set +e
  log "RÜCKSPRUNG ($grund) auf $ALT"
  starten "$ALT"
  if [ "$migriert" = 1 ]; then
    log "Datenbank wurde umgestellt: Sicherung $STAND einspielen"
    dc exec -T backend bash -c 'set -e; d="$0"
      bench --site "$1" restore "$(ls "$d"/*-database.sql.gz | head -1)" \
        --with-public-files "$(ls "$d"/*-files.tar | grep -v private-files | head -1)" \
        --with-private-files "$(ls "$d"/*-private-files.tar | head -1)" \
        --db-root-username root --db-root-password "$2" --force' "$ORDNER" "$TC_SITE" "$TC_DB_ROOT_PASSWORD"
    local einspielen=$?
  else
    local einspielen=0
  fi
  bench_site set-maintenance-mode off
  festhalten "$ALT"
  if [ "$einspielen" != 0 ]; then
    raven "Backoffice: Auslieferung von $NEU fehlgeschlagen ($grund). Rücksprung auf $ALT, aber Sicherung $STAND ließ sich NICHT einspielen. Bitte sofort prüfen."
    exit 3
  fi
  if rauchtest 0; then
    raven "Backoffice: Auslieferung von $NEU fehlgeschlagen ($grund). Zurück auf $ALT$([ "$migriert" = 1 ] && echo " mit Sicherung $STAND"); Rauchtest grün."
  else
    raven "Backoffice: Auslieferung von $NEU fehlgeschlagen ($grund). Zurück auf $ALT, Rauchtest danach ROT. Bitte sofort prüfen."
  fi
  exit 1
}
trap 'ruecksprung "Schritt $schritt"' ERR

schritt="Wartungsmodus"; log "$schritt an (bisher $ALT)"
bench_site set-maintenance-mode on
schritt="Sicherung"; log "$schritt nach $ORDNER"
bench_site backup --with-files --backup-path "$ORDNER"
schritt="Wechsel auf neues Image"; log "$schritt: $NEU"
starten "$NEU"
migriert=1
schritt="bench migrate"; log "$schritt"
bench_site migrate
schritt="Rauchtest"; log "$schritt"
bench_site execute tc_backoffice.betrieb.rauchtest.ausfuehren --kwargs "{\"schreiben\": $SCHREIBEN}"
bench_site set-maintenance-mode off
"$(dirname "$0")/rauchtest_http.sh"
if [ "$UEBEN" = 1 ]; then
  schritt="Übung"
  ruecksprung "Übung des Rücksprungs"
fi

trap - ERR
festhalten "$NEU"
# Nur die letzten Sicherungen vor einer Auslieferung bleiben hier; die dauerhafte Sicherung macht restic (BO-22).
dc exec -T backend bash -c 'ls -1d "$0"/*/ | sort | head -n -"$1" | xargs -r rm -r --' "$ABLAGE" "$BEHALTEN" \
  || log "Alte Sicherungen nicht aufgeräumt"
raven "Backoffice: $NEU ausgeliefert (vorher $ALT), Sicherung $STAND, Rauchtest grün."
log "Ausgeliefert: $NEU"
