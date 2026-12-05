"""Geheimnisse externer Dienste: nie im Repository, nie in der Datenbank.

Gelesen wird in dieser Reihenfolge aus dem Container: Umgebungsvariable TC_<NAME>, eine Datei
(TC_<NAME>_DATEI, etwa ein Docker-Secret) oder site_config.json (tc_<name>).
"""

import os

import frappe


def lesen(name: str) -> str | None:
	gross = f"TC_{name.upper()}"
	wert = os.environ.get(gross)
	datei = os.environ.get(f"{gross}_DATEI")
	if not wert and datei and os.path.exists(datei):
		with open(datei, encoding="utf-8") as f:
			wert = f.read().strip()
	return wert or frappe.conf.get(f"tc_{name.lower()}") or None
