#!/bin/bash
# BO-22: Nächtliches Nachziehen des geprüften Images (Anbindung an BO-21, scripts/ausrollen.sh).
# Die CI legt nach grünem Aktualisierungstest das Image als ghcr.io/leleniet/tc_backoffice:main ab.
#   test-office: zieht jede Nacht den neuesten Stand von :main und liefert ihn aus (Rauchtest schreibt).
#   office:      liefert einen Stand erst aus, wenn er seit mindestens TC_WARTEZEIT_STUNDEN (Vorgabe 20)
#                unverändert auf :main liegt, test-office ihn also eine Nacht lang hatte. Der Rauchtest liest nur.
# Gesperrt, solange /etc/tc-backoffice/ausrollen-gesperrt besteht (etwa nach einem roten Lauf auf test-office).
# Umgebung aus /etc/tc-backoffice/sicherung.env und server.env: TC_COMPOSE, TC_SITE, TC_IMAGE_DATEI,
# TC_DB_ROOT_PASSWORD_DATEI, TC_RAUCHTEST_BENUTZER, TC_RAUCHTEST_PASSWORT.
set -euo pipefail

REPO=${TC_REPO:-/opt/tc_backoffice}
ROLLE=$(cat /etc/tc-backoffice/rolle)
QUELLE=${TC_IMAGE_QUELLE:-ghcr.io/leleniet/tc_backoffice:main}
STAND_DATEI=${TC_KANDIDAT_DATEI:-/var/lib/tc-backoffice/kandidat}
WARTEN=$(( ${TC_WARTEZEIT_STUNDEN:-20} * 3600 ))
SPERRE=/etc/tc-backoffice/ausrollen-gesperrt

log() { echo "[$(TZ=Europe/Berlin date '+%d.%m. %H:%M:%S')] $*"; }

if [ -e "$SPERRE" ]; then
	log "Ausrollen gesperrt: $(cat "$SPERRE")"
	exit 0
fi
# Ohne TC_COMPOSE fiele scripts/lib_betrieb.sh auf die Entwicklungs-Compose zurück und hielte die Server-Umgebung an.
export TC_COMPOSE=${TC_COMPOSE:-docker compose -f $REPO/deploy/compose.server.yaml --env-file /etc/tc-backoffice/server.env --env-file /etc/tc-backoffice/image.env}
TC_DB_ROOT_PASSWORD=$(cat "${TC_DB_ROOT_PASSWORD_DATEI:-/etc/tc-backoffice/geheimnisse/db_root_passwort}")
export TC_DB_ROOT_PASSWORD

docker pull -q "$QUELLE" >/dev/null
# Immer mit Prüfsumme ausliefern, damit beide Server genau dasselbe Image fahren
NEU=$(docker image inspect -f '{{index .RepoDigests 0}}' "$QUELLE")
LAEUFT=$(grep -s '^TC_IMAGE=' "$TC_IMAGE_DATEI" | cut -d= -f2- || true)
if [ "$NEU" = "$LAEUFT" ]; then
	log "Stand $NEU läuft bereits"
	exit 0
fi

case "$ROLLE" in
	test)
		"$REPO/scripts/ausrollen.sh" "$NEU" --schreiben
		;;
	office)
		jetzt=$(date +%s)
		{ read -r kandidat seit <"$STAND_DATEI"; } 2>/dev/null || { kandidat=""; seit=0; }
		if [ "$kandidat" != "$NEU" ]; then
			mkdir -p "$(dirname "$STAND_DATEI")"
			echo "$NEU $jetzt" >"$STAND_DATEI"
			log "Neuer Stand $NEU vorgemerkt; ausgeliefert frühestens nach $(( WARTEN / 3600 )) Stunden"
			exit 0
		fi
		if [ $(( jetzt - seit )) -lt "$WARTEN" ]; then
			log "Stand $NEU wartet noch auf die Nacht auf test-office"
			exit 0
		fi
		"$REPO/scripts/ausrollen.sh" "$NEU"
		;;
	*)
		echo "Unbekannte Rolle: $ROLLE" >&2
		exit 2
		;;
esac
