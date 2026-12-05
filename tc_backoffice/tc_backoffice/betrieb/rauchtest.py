"""Rauchtest der Hauptabläufe nach Bau, Aktualisierung und Auslieferung.

Aufruf:  bench --site <site> execute tc_backoffice.betrieb.rauchtest.ausfuehren --kwargs '{"schreiben": 1}'

- schreiben=0 (Produktion): liest nur. Nichts wird angelegt, keine Rechnungsnummer verbraucht.
- schreiben=1 (Prüfumgebung, Testumgebung): legt zusätzlich einen Kunden, eine Rechnung und ein Ticket an,
  prüft die Beträge Cent-genau und nimmt alles per Sicherungspunkt wieder zurück (auch den Nummernkreis).

Die Anmeldung über HTTP prüft scripts/rauchtest_http.sh von außen. Ein Fehler bricht mit Ausnahme ab,
damit bench mit einem Fehlercode endet; vorher steht jede Prüfung mit Ergebnis im Protokoll.
"""

from decimal import Decimal

import frappe
from frappe.utils import today

# Apps, ohne die das Backoffice nicht arbeitet. Übrige Apps prüft die Liste der installierten Apps.
PFLICHT_APPS = ("frappe", "erpnext", "crm", "helpdesk", "tc_backoffice")
SICHERUNGSPUNKT = "tc_rauchtest"


class RauchtestFehler(Exception):
	pass


def ausfuehren(schreiben: int = 0) -> dict:
	frappe.set_user("Administrator")
	ergebnis: dict[str, str] = {}

	def pruefe(name, schritt):
		try:
			ergebnis[name] = schritt() or "ok"
		except Exception as fehler:
			ergebnis[name] = f"FEHLER: {type(fehler).__name__}: {fehler}"

	pruefe("Datenbank", _datenbank)
	pruefe("Apps", _apps)
	pruefe("Rechnungen lesen", lambda: _lesen("Sales Invoice"))
	pruefe("Tickets lesen", lambda: _lesen("HD Ticket"))
	pruefe("Einstellungen", lambda: frappe.get_single("TC Einstellungen") and "ok")
	if int(schreiben):
		frappe.db.savepoint(SICHERUNGSPUNKT)
		try:
			pruefe("Rechnung anlegen", _rechnung_anlegen)
			pruefe("Ticket anlegen", _ticket_anlegen)
		finally:
			frappe.db.rollback(save_point=SICHERUNGSPUNKT)

	for name, wert in ergebnis.items():
		print(f"Rauchtest {name}: {wert}")
	fehler = [n for n, w in ergebnis.items() if w.startswith("FEHLER")]
	if fehler:
		raise RauchtestFehler("Rauchtest rot: " + ", ".join(fehler))
	return ergebnis


def _datenbank():
	if frappe.db.sql("select 1")[0][0] != 1:
		raise RauchtestFehler("Datenbank antwortet nicht")
	return f"{frappe.db.count('Patch Log')} Patches"


def _apps():
	installiert = frappe.get_installed_apps()
	fehlend = [a for a in PFLICHT_APPS if a not in installiert]
	if fehlend:
		raise RauchtestFehler("nicht installiert: " + ", ".join(fehlend))
	for app in installiert:
		frappe.get_module(app)  # jede installierte App lässt sich laden
	return f"{len(installiert)} Apps"


def _lesen(doctype):
	frappe.get_meta(doctype)
	anzahl = frappe.db.count(doctype)
	frappe.get_list(doctype, fields=["name"], limit=1)
	return f"{anzahl} vorhanden"


def _rechnung_anlegen():
	from tc_backoffice.einrichtung.grunddaten import ARTIKEL, firma

	code, _name, _einheit, _konto, preis = ARTIKEL[0]
	kunde = frappe.get_doc(
		{"doctype": "Customer", "customer_name": "Rauchtest Bildungsträger", "customer_type": "Company"}
	).insert(ignore_permissions=True)
	rechnung = frappe.get_doc(
		{
			"doctype": "Sales Invoice",
			"company": firma(),
			"customer": kunde.name,
			"posting_date": today(),
			"due_date": today(),
			"items": [{"item_code": code, "qty": 1000, "rate": preis}],
		}
	)
	rechnung.set_missing_values()
	rechnung.insert(ignore_permissions=True)
	soll = (Decimal(str(preis)) * 1000).quantize(Decimal("0.01"))
	ist = Decimal(str(rechnung.net_total)).quantize(Decimal("0.01"))
	if ist != soll:
		raise RauchtestFehler(f"Nettobetrag {ist} statt {soll}")
	rechnung.submit()
	return f"{rechnung.doctype} netto {ist}"


def _ticket_anlegen():
	ticket = frappe.get_doc(
		{
			"doctype": "HD Ticket",
			"subject": "Rauchtest",
			"description": "Rauchtest nach Wechsel des Images",
			"raised_by": "rauchtest@example.com",
		}
	).insert(ignore_permissions=True)
	if not frappe.db.exists("HD Ticket", ticket.name):
		raise RauchtestFehler("Ticket nicht gespeichert")
	return "ok"


def beispieldaten():
	"""Erfundene Daten für den Aktualisierungstest ohne Sicherung: ein Kunde, eine gebuchte Rechnung, ein Ticket.

	Nur für Wegwerf-Sites der Prüfung; bleibt gespeichert, damit bench migrate auf echte Zeilen trifft.
	"""
	frappe.set_user("Administrator")
	_rechnung_anlegen()
	_ticket_anlegen()
	frappe.db.commit()
	print("Beispieldaten angelegt")
