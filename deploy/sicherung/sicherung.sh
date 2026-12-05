#!/bin/bash
# BO-22: Sicherung mit restic, verschlüsselt, in die Storage Box und als zweite Kopie an einen anderen Ort.
#   sicherung.sh db        Datenbank (Planer: alle vier Stunden)
#   sicherung.sh dateien   Datenbank und Dateien (Planer: täglich)
#   sicherung.sh pruefen   restic check beider Ablagen und Aufräumen nach Aufbewahrung (Planer: wöchentlich)
# Umgebung aus /etc/tc-backoffice/sicherung.env (nie im Repository), Ablauf docs/BETRIEB.md:
#   RESTIC_REPOSITORY, RESTIC_PASSWORD_FILE    erste Ablage (Unterkonto der Storage Box, sftp:)
#   TC_RESTIC_ZWEITE, TC_RESTIC_ZWEITE_PASSWORT_DATEI   zweite Ablage (rest-server im Nur-Anhängen-Modus)
#   TC_COMPOSE, TC_SITE                         wie in scripts/lib_betrieb.sh
#   TC_SICHERUNG_PUSH_URL                       Push-Überwachung in Uptime Kuma (bleibt sie aus, Alarm)
set -euo pipefail

ART=${1:?Aufruf: sicherung.sh db|dateien|pruefen}
TC_SITE=${TC_SITE:?TC_SITE fehlt}
TC_COMPOSE=${TC_COMPOSE:?TC_COMPOSE fehlt}
RESTIC=${RESTIC:-restic}
# Aufbewahrung nach Plan: Tagesstände 30 Tage, Monatsstände 12 Monate
BEHALTEN=(--keep-within-daily 30d --keep-monthly 12)
# Arbeitsordner im Container (Volume „sicherung“), nie unter sites/*/private/backups
IM_CONTAINER=/home/frappe/sicherung
ZIEL=${TC_SICHERUNG_ORDNER:-/var/lib/tc-backoffice/sicherung}

log() { echo "[$(TZ=Europe/Berlin date '+%d.%m. %H:%M:%S')] $*"; }
dc() { $TC_COMPOSE "$@"; }

melden() {
	local status=$1 text=$2
	[ -n "${TC_SICHERUNG_PUSH_URL:-}" ] || return 0
	curl -fsS -m 10 --get --data-urlencode "status=$status" --data-urlencode "msg=$text" \
		"$TC_SICHERUNG_PUSH_URL" >/dev/null || log "Uptime Kuma nicht erreichbar"
}
trap 'melden down "Sicherung $ART gescheitert (Zeile $LINENO)"' ERR

zweite() {
	[ -n "${TC_RESTIC_ZWEITE:-}" ] || { log "Zweite Ablage nicht eingerichtet"; return 0; }
	RESTIC_FROM_REPOSITORY="$RESTIC_REPOSITORY" RESTIC_FROM_PASSWORD_FILE="$RESTIC_PASSWORD_FILE" \
		RESTIC_REPOSITORY="$TC_RESTIC_ZWEITE" RESTIC_PASSWORD_FILE="$TC_RESTIC_ZWEITE_PASSWORT_DATEI" \
		"$RESTIC" copy "$@"
}

sichern() {
	local stand ordner
	stand=$(date -u +%Y%m%dT%H%M%SZ)
	ordner="$IM_CONTAINER/$stand"
	local mit_dateien=()
	[ "$ART" = dateien ] && mit_dateien=(--with-files)
	log "Sicherung $ART: bench backup"
	dc exec -T backend bench --site "$TC_SITE" backup "${mit_dateien[@]}" --backup-path "$ordner"
	# Fester Pfad auf dem Server, damit restic den Vorgänger findet und nur Änderungen liest
	local hier="$ZIEL/aktuell"
	mkdir -p "$ZIEL"
	rm -rf "${hier:?}"
	dc cp "backend:$ordner" "$hier"
	dc exec -T backend rm -rf "${ordner:?}"
	# bench legt die site_config.json mit ab (db_name, db_password, encryption_key); der
	# encryption_key liegt zusätzlich offline (docs/BETRIEB.md).
	echo "$stand" >"$hier/STAND"
	chmod -R go-rwx "$ZIEL"
	log "restic backup"
	"$RESTIC" backup --host "$TC_SITE" --tag "$ART" --tag "site:$TC_SITE" "$hier"
	rm -rf "${hier:?}"
	zweite --tag "$ART" --host "$TC_SITE"
	melden up "Sicherung $ART $stand"
	log "Fertig: $stand"
}

pruefen() {
	log "Aufräumen der ersten Ablage"
	"$RESTIC" forget --host "$TC_SITE" --group-by host,tags "${BEHALTEN[@]}" --prune
	log "restic check (Stichprobe 5 % der Daten)"
	"$RESTIC" check --read-data-subset=5%
	if [ -n "${TC_RESTIC_ZWEITE:-}" ]; then
		# Die zweite Ablage nimmt nur an; aufgeräumt wird sie auf ihrem eigenen Server.
		RESTIC_REPOSITORY="$TC_RESTIC_ZWEITE" RESTIC_PASSWORD_FILE="$TC_RESTIC_ZWEITE_PASSWORT_DATEI" \
			"$RESTIC" check
	fi
	melden up "Prüfung der Sicherung"
}

case "$ART" in
	db | dateien) sichern ;;
	pruefen) pruefen ;;
	*) echo "Unbekannt: $ART" >&2; exit 2 ;;
esac
