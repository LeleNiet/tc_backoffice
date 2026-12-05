"""Meldung aus den Betriebsskripten (Auslieferung, Rücksprung) in den Raven-Kanal der Einstellungen.

Aufruf:  bench --site <site> execute tc_backoffice.betrieb.melden.raven --kwargs '{"text": "…"}'
"""

import frappe

from tc_backoffice.meldungen import raven_melden


def raven(text: str) -> bool:
	geschrieben = raven_melden(text)
	frappe.db.commit()
	print("Raven: gemeldet" if geschrieben else "Raven: kein Kanal eingerichtet, nur Protokoll")
	return geschrieben
