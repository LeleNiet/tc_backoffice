"""Meldungen nach außen: Alarm in Raven und Herzschlag an Uptime Kuma.

Beide Wege dürfen den Ablauf, der sie aufruft, nie abbrechen: Fehler werden protokolliert.
"""

import frappe
import requests

from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import einstellungen


def raven_melden(text: str) -> bool:
	"""Schreibt einen Alarm in den Raven-Kanal aus den Einstellungen. Gibt zurück, ob er geschrieben wurde.

	Die Meldung liegt in der Transaktion des Aufrufers: Wer danach zurückrollt, muss vorher committen.
	"""
	kanal = einstellungen().raven_kanal
	if not kanal or "raven" not in frappe.get_installed_apps():
		return False
	try:
		kanal_id = frappe.db.get_value("Raven Channel", {"channel_name": kanal, "is_archived": 0}, "name")
		if not kanal_id:
			frappe.log_error(f"Raven-Kanal {kanal} fehlt", "TC Meldung")
			return False
		frappe.get_doc(
			{"doctype": "Raven Message", "channel_id": kanal_id, "text": text, "message_type": "Text"}
		).insert(ignore_permissions=True)
		return True
	except Exception:
		frappe.log_error(title="TC Meldung an Raven fehlgeschlagen")
		return False


def herzschlag(status: str = "up", nachricht: str = "OK") -> bool:
	"""Meldet sich bei Uptime Kuma (Push-Überwachung). Bleibt der Herzschlag aus, schlägt Uptime Kuma Alarm."""
	url = einstellungen().get_password("uptime_kuma_url", raise_exception=False)
	if not url:
		return False
	try:
		antwort = requests.get(url, params={"status": status, "msg": nachricht}, timeout=10)
	except requests.RequestException as fehler:
		# Die Adresse enthält das Token: nur die Art des Fehlers protokollieren, keinen Traceback.
		frappe.log_error(title="TC Herzschlag an Uptime Kuma fehlgeschlagen", message=type(fehler).__name__)
		return False
	if not antwort.ok:
		frappe.log_error(title="TC Herzschlag an Uptime Kuma abgelehnt", message=f"HTTP {antwort.status_code}")
	return antwort.ok
