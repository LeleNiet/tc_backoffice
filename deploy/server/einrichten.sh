#!/bin/bash
# BO-22: Grundeinrichtung eines frischen Hetzner-Servers (Debian 13) für office oder test-office.
# Läuft einmal als root, wiederholbar. Startet nichts von der Anwendung; das folgt nach docs/BETRIEB.md.
#   einrichten.sh office|test
# Voraussetzung: Repository liegt unter /opt/tc_backoffice (Lesezugang per Deploy-Schlüssel).
set -euo pipefail

ROLLE=${1:?Aufruf: einrichten.sh office|test}
case "$ROLLE" in office | test) ;; *) echo "office oder test" >&2; exit 2 ;; esac
REPO=/opt/tc_backoffice
[ -d "$REPO/deploy" ] || { echo "Repository fehlt unter $REPO" >&2; exit 1; }
export DEBIAN_FRONTEND=noninteractive

echo "== Pakete und automatische Sicherheitsupdates"
apt-get update -q
apt-get install -y -q ca-certificates curl gnupg fail2ban restic unattended-upgrades jq
dpkg-reconfigure -f noninteractive unattended-upgrades

echo "== Docker aus der Paketquelle von Docker"
if ! command -v docker >/dev/null; then
	install -m 0755 -d /etc/apt/keyrings
	curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
	chmod a+r /etc/apt/keyrings/docker.asc
	. /etc/os-release
	echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian $VERSION_CODENAME stable" \
		>/etc/apt/sources.list.d/docker.list
	apt-get update -q
	apt-get install -y -q docker-ce docker-ce-cli containerd.io docker-compose-plugin
fi
# Protokolle der Container begrenzen
if [ ! -f /etc/docker/daemon.json ]; then
	echo '{"log-driver": "local", "log-opts": {"max-size": "20m", "max-file": "5"}}' >/etc/docker/daemon.json
	systemctl restart docker
fi

echo "== SSH nur mit Schlüssel"
cat >/etc/ssh/sshd_config.d/10-tc.conf <<'SSH'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin prohibit-password
SSH
sshd -t && systemctl reload ssh

echo "== Ordner für Geheimnisse, Protokolle und Sicherung"
install -d -m 0700 /etc/tc-backoffice /etc/tc-backoffice/geheimnisse
install -d -m 0750 /var/log/tc-backoffice /var/lib/tc-backoffice
for v in server.env sicherung.env image.env; do
	[ -f "/etc/tc-backoffice/$v" ] || install -m 0600 /dev/null "/etc/tc-backoffice/$v"
done

echo "== fail2ban"
install -m 0644 "$REPO/deploy/server/fail2ban/filter.d/tc-anmeldung.conf" /etc/fail2ban/filter.d/
install -m 0644 "$REPO/deploy/server/fail2ban/jail.d/tc-backoffice.conf" /etc/fail2ban/jail.d/
touch /var/log/tc-backoffice/zugriff.log
systemctl enable --now fail2ban
fail2ban-client reload

echo "== Zeitplan der Sicherung und des nächtlichen Nachziehens"
install -m 0644 "$REPO"/deploy/sicherung/systemd/* /etc/systemd/system/
systemctl daemon-reload
systemctl enable tc-sicherung-db.timer tc-sicherung-dateien.timer tc-sicherung-pruefen.timer tc-nachziehen.timer

echo "== Kennzeichen der Umgebung"
echo "$ROLLE" >/etc/tc-backoffice/rolle

echo "Fertig. Weiter mit docs/BETRIEB.md, Abschnitt „Erster Start“."
