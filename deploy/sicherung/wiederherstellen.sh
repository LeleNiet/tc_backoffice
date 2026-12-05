#!/bin/bash
# BO-22: Stand aus restic in eine Site zurückspielen.
#   wiederherstellen.sh [<Stand>] [<Ziel-Site>]
#   <Stand>      restic-Kennung oder „latest“ (Vorgabe: letzter Stand mit Dateien)
#   <Ziel-Site>  Vorgabe TC_SITE. Eine andere Site wird neu angelegt: so wird geübt, ohne die laufende
#                Site anzufassen. Die laufende Site wird überschrieben, nur nach Rücksprache.
# Umgebung wie sicherung.sh, dazu TC_DB_ROOT_PASSWORD (aus dem Geheimnisspeicher).
# Der encryption_key kommt aus der mitgesicherten site_config (…-site_config_backup.json), damit gespeicherte Passwörter lesbar bleiben.
set -euo pipefail

STAND=${1:-latest}
TC_SITE=${TC_SITE:?TC_SITE fehlt}
TC_COMPOSE=${TC_COMPOSE:?TC_COMPOSE fehlt}
ZIEL_SITE=${2:-$TC_SITE}
: "${TC_DB_ROOT_PASSWORD:?TC_DB_ROOT_PASSWORD fehlt}"
RESTIC=${RESTIC:-restic}
ARBEIT=$(mktemp -d /var/tmp/tc-wiederherstellung.XXXXXX)
IM_CONTAINER=/home/frappe/sicherung/wiederherstellung
trap 'rm -rf "${ARBEIT:?}"' EXIT

log() { echo "[$(TZ=Europe/Berlin date '+%d.%m. %H:%M:%S')] $*"; }
dc() { $TC_COMPOSE "$@"; }

filter=(--host "$TC_SITE")
[ "$STAND" = latest ] && filter+=(--tag dateien)
log "restic restore $STAND"
"$RESTIC" restore "$STAND" "${filter[@]}" --target "$ARBEIT"
QUELLE=$(dirname "$(find "$ARBEIT" -name STAND -print -quit)")
[ -d "$QUELLE" ] || { echo "Im Stand fehlt die Datei STAND" >&2; exit 1; }
log "Stand $(cat "$QUELLE/STAND")"

dc exec -T -u root backend rm -rf "${IM_CONTAINER:?}"
dc cp "$QUELLE" "backend:$IM_CONTAINER"
# docker cp legt als root an; bench läuft als frappe
dc exec -T -u root backend chown -R "$(dc exec -T backend id -u):$(dc exec -T backend id -g)" "$IM_CONTAINER"

datei() { dc exec -T backend bash -c "ls $IM_CONTAINER/*$1 2>/dev/null | head -1"; }
SQL=$(datei -database.sql.gz)
OEFFENTLICH=$(datei -files.tar)
PRIVAT=$(datei -private-files.tar)
KONF=$(datei -site_config_backup.json)
[ -n "$SQL" ] && [ -n "$KONF" ] || { echo "Datenbank oder site_config fehlt im Stand" >&2; exit 1; }
args=("$SQL" --db-root-username root --db-root-password "$TC_DB_ROOT_PASSWORD" --force --non-interactive)
[ -n "$OEFFENTLICH" ] && args+=(--with-public-files "$OEFFENTLICH")
[ -n "$PRIVAT" ] && args+=(--with-private-files "$PRIVAT")

if ! dc exec -T backend test -d "sites/$ZIEL_SITE"; then
	# bench restore verlangt eine bestehende Site: zuerst leer aus demselben Abzug anlegen
	log "Site $ZIEL_SITE neu anlegen"
	dc exec -T backend bench new-site "$ZIEL_SITE" --source-sql "$SQL" --mariadb-user-host-login-scope='%' \
		--db-root-username root --db-root-password "$TC_DB_ROOT_PASSWORD" \
		--admin-password "$(head -c 24 /dev/urandom | base64)"
fi
log "bench restore nach $ZIEL_SITE"
dc exec -T backend bench --site "$ZIEL_SITE" restore "${args[@]}"
dc exec -T backend python3 - "$KONF" "sites/$ZIEL_SITE/site_config.json" <<'PY'
import json, sys
quelle, ziel = sys.argv[1], sys.argv[2]
schluessel = json.load(open(quelle)).get("encryption_key")
konf = json.load(open(ziel))
if schluessel and konf.get("encryption_key") != schluessel:
	konf["encryption_key"] = schluessel
	json.dump(konf, open(ziel, "w"), indent=1)
	print("encryption_key aus der Sicherung übernommen")
PY
dc exec -T backend bench --site "$ZIEL_SITE" migrate
dc exec -T -u root backend rm -rf "${IM_CONTAINER:?}"
log "Fertig. Danach: Rauchtest (scripts/rauchtest_http.sh) und Eintrag im Übungsprotokoll docs/BETRIEB.md"
