"""BO-22: Prüfungen der Serverdateien ohne Server und ohne Docker. Aufruf: python3 scripts/test_server.py"""

import re
import subprocess
import unittest
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
DEPLOY = WURZEL / "deploy"


def failregex() -> re.Pattern:
	text = (DEPLOY / "server/fail2ban/filter.d/tc-anmeldung.conf").read_text()
	muster = re.search(r"^failregex\s*=\s*(.+)$", text, re.M).group(1)
	# <HOST> ersetzt fail2ban durch einen Ausdruck für IPv4/IPv6/Namen
	return re.compile(muster.replace("<HOST>", r"(?P<host>[0-9A-Fa-f:.]+)"))


class TestServer(unittest.TestCase):
	def test_fail2ban_zaehlt_nur_gescheiterte_anmeldungen(self):
		zeilen = (WURZEL / "scripts/testdaten/caddy_zugriff.log").read_text().splitlines()
		treffer = [m.group("host") for z in zeilen if (m := failregex().search(z))]
		self.assertEqual(treffer, ["198.51.100.7"], "nur POST /api/method/login mit 401")

	def test_skripte_sind_gueltiges_bash(self):
		skripte = sorted(DEPLOY.rglob("*.sh"))
		self.assertGreaterEqual(len(skripte), 4)
		for skript in skripte:
			ergebnis = subprocess.run(["bash", "-n", str(skript)], capture_output=True, text=True)
			self.assertEqual(ergebnis.returncode, 0, f"{skript}: {ergebnis.stderr}")

	def test_vorderseite_mit_hsts_und_noindex(self):
		for datei in ("server/Caddyfile", "ueberwachung/Caddyfile"):
			text = (DEPLOY / datei).read_text()
			self.assertIn("Strict-Transport-Security", text, datei)
		text = (DEPLOY / "server/Caddyfile").read_text()
		self.assertIn('X-Robots-Tag "noindex, nofollow"', text)
		self.assertIn("Disallow: /", text)
		self.assertIn("not remote_ip {$TC_ERLAUBTE_NETZE}", text)

	def test_server_compose_ohne_geheimnisse_und_offene_ports(self):
		text = (DEPLOY / "compose.server.yaml").read_text()
		self.assertNotIn("MARIADB_ROOT_PASSWORD:", text, "Passwort nur als Datei")
		self.assertIn("MARIADB_ROOT_PASSWORD_FILE", text)
		self.assertIn("developer_mode 0", text)
		self.assertNotIn("produkt-sim", text, "kein Simulator auf Servern")
		# Nach außen nur Caddy (80/443); das Frontend nur auf 127.0.0.1
		offen = re.findall(r'^\s+- "(?!127\.0\.0\.1)([^"]+)"$', text, re.M)
		self.assertEqual(sorted(offen), ["443:443", "443:443/udp", "80:80"])

	def test_echtzeit_fragt_frappe_intern_nicht_ueber_caddy(self):
		text = (DEPLOY / "compose.server.yaml").read_text()
		self.assertIn("bench set-config -g webserver_host backend;", text)
		self.assertIn("bench set-config -gp webserver_port 8000;", text)

	def test_fremde_images_fest_verankert(self):
		for datei in ("compose.server.yaml", "ueberwachung/compose.yaml"):
			for image in re.findall(r"image: (\S+)", (DEPLOY / datei).read_text()):
				if image.startswith(("caddy", "louislam", "restic")):
					self.assertIn("@sha256:", image, f"{datei}: {image}")

	def test_aufbewahrung_wie_im_plan(self):
		for datei in ("sicherung/sicherung.sh", "ueberwachung/aufraeumen.sh"):
			text = (DEPLOY / datei).read_text()
			self.assertIn("--keep-within-daily 30d", text, datei)
			self.assertIn("--keep-monthly 12", text, datei)
			self.assertIn("--group-by host,tags", text, datei)

	def test_zweite_kopie_nur_anhaengen(self):
		self.assertIn("--append-only", (DEPLOY / "ueberwachung/compose.yaml").read_text())
		self.assertNotIn("forget", (DEPLOY / "sicherung/sicherung.sh").read_text().split("TC_RESTIC_ZWEITE")[-1])

	def test_nachziehen_produktion_wartet_und_liest_nur(self):
		text = (DEPLOY / "server/nachziehen.sh").read_text()
		self.assertIn('ausrollen.sh" "$NEU" --schreiben', text, "test-office schreibt im Rauchtest")
		self.assertIn('ausrollen.sh" "$NEU"\n', text, "office liest nur")
		self.assertIn("RepoDigests", text, "immer mit Prüfsumme")
		self.assertIn("ausrollen-gesperrt", text)
		self.assertIn("TC_WARTEZEIT_STUNDEN:-20", text)
		self.assertIn("tc-nachziehen.timer", (DEPLOY / "server/einrichten.sh").read_text())

	def test_nachziehen_nutzt_server_compose(self):
		"""Ohne TC_COMPOSE fiele lib_betrieb.sh auf die Entwicklungs-Compose zurück (06.12.2026 hielt das test-office an)."""
		text = (DEPLOY / "server/nachziehen.sh").read_text()
		self.assertIn("export TC_COMPOSE=${TC_COMPOSE:-docker compose -f $REPO/deploy/compose.server.yaml", text)
		self.assertLess(text.index("export TC_COMPOSE"), text.index("\"$REPO/scripts/ausrollen.sh\""))

	def test_zeitplan_alle_vier_stunden_und_taeglich(self):
		systemd = DEPLOY / "sicherung/systemd"
		self.assertIn("00/4:15:00", (systemd / "tc-sicherung-db.timer").read_text())
		self.assertIn("Unit=tc-sicherung@dateien.service", (systemd / "tc-sicherung-dateien.timer").read_text())


if __name__ == "__main__":
	unittest.main()
