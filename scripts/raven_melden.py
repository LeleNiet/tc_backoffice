#!/usr/bin/env python3
"""Meldung aus der CI in einen Raven-Kanal (BO-21), über die REST-Schnittstelle einer Frappe-Site.

Aufruf: python3 scripts/raven_melden.py "<Text>"
Umgebung (Geheimnisse der CI, nie im Repository):
  TC_RAVEN_URL      Adresse der Site mit Raven, z. B. https://test-office.traeger-complete.de
  TC_RAVEN_TOKEN    API-Schlüssel und -Geheimnis eines Dienstkontos als „schlüssel:geheimnis“
  TC_RAVEN_KANAL    Kennung des Raven-Kanals (Name des Raven Channel)
Fehlt etwas, steht die Meldung nur im Protokoll (Ausgang 0): Eine Meldung darf den Lauf nie abbrechen.
"""
import json
import os
import sys
import urllib.error
import urllib.request


def anfrage(url: str, token: str, kanal: str, text: str) -> urllib.request.Request:
	if not url.startswith("https://") and not url.startswith("http://127.0.0.1"):
		raise ValueError("TC_RAVEN_URL nur über https")
	daten = json.dumps({"channel_id": kanal, "text": text, "message_type": "Text"}).encode()
	return urllib.request.Request(
		url.rstrip("/") + "/api/resource/Raven%20Message",
		data=daten,
		method="POST",
		headers={"Authorization": f"token {token}", "Content-Type": "application/json"},
	)


def melden(text: str, umgebung=os.environ, oeffnen=urllib.request.urlopen) -> bool:
	url, token, kanal = (umgebung.get(k, "") for k in ("TC_RAVEN_URL", "TC_RAVEN_TOKEN", "TC_RAVEN_KANAL"))
	print(f"Meldung: {text}")
	if not (url and token and kanal):
		print("Raven nicht eingerichtet (TC_RAVEN_URL, TC_RAVEN_TOKEN, TC_RAVEN_KANAL): nur Protokoll")
		return False
	try:
		with oeffnen(anfrage(url, token, kanal, text), timeout=30) as antwort:
			ok = 200 <= antwort.status < 300
	except (urllib.error.URLError, ValueError, TimeoutError) as fehler:
		# Kein Traceback: die Anfrage enthält das Token.
		print(f"Raven nicht erreichbar: {type(fehler).__name__}")
		return False
	print("Raven: gemeldet" if ok else "Raven: abgelehnt")
	return ok


if __name__ == "__main__":
	melden(" ".join(sys.argv[1:]) or "Meldung ohne Text")
	sys.exit(0)
