"""Freigabe: Gebucht wird nur durch einen Menschen.

- Alles, was ohne Menschen läuft (Abruf bei Revolut, KI, Zuordnung), läuft in automatik().
  Darin wird kein Dokument gebucht; einzige Ausnahme ist der Kontoumsatz selbst (Bank Transaction),
  der in ERPNext keine Buchung erzeugt, sondern nur den Auszug abbildet.
- Eine Eingangsrechnung aus einem Beleg lässt sich nur buchen, wenn keine Dublette vorliegt und
  offene Prüfhinweise ausdrücklich bestätigt sind.
"""

from contextlib import contextmanager

import frappe
from frappe import _

ERLAUBT_IN_AUTOMATIK = {"Bank Transaction"}


@contextmanager
def automatik():
	vorher = frappe.flags.tc_automatik
	frappe.flags.tc_automatik = True
	try:
		yield
	finally:
		frappe.flags.tc_automatik = vorher


def in_automatik() -> bool:
	return bool(frappe.flags.tc_automatik)


def nie_automatisch_buchen(doc, method=None):
	"""doc_events "*" before_submit: Die Automatik bucht nie und löst nie eine Zahlung aus."""
	if in_automatik() and doc.doctype not in ERLAUBT_IN_AUTOMATIK:
		frappe.throw(
			_("Automatische Abläufe buchen nicht. {0} muss ein Mensch freigeben.").format(_(doc.doctype))
		)


def eingangsrechnung_freigeben(doc, method=None):
	"""Purchase Invoice before_submit: Prüfung des Belegs muss bestanden oder bestätigt sein."""
	if not doc.get("tc_beleg"):
		return
	if frappe.session.user == "Guest":
		frappe.throw(_("Nur angemeldete Personen dürfen buchen."))
	doppelt = frappe.db.get_value(
		"Purchase Invoice",
		{"supplier": doc.supplier, "bill_no": doc.bill_no, "docstatus": 1, "name": ["!=", doc.name]},
		"name",
	)
	if doc.bill_no and doppelt:
		frappe.throw(
			_("Die Rechnungsnummer {0} ist beim Lieferanten schon gebucht: {1}.").format(doc.bill_no, doppelt)
		)
	hinweise = frappe.db.get_value("TC Beleg", doc.tc_beleg, "hinweise")
	if hinweise and not doc.get("tc_pruefung_bestaetigt"):
		frappe.throw(
			_(
				"Der Beleg hat offene Prüfhinweise. Bitte prüfen und „Prüfhinweise gesehen“ setzen:<br>{0}"
			).format(frappe.utils.escape_html(hinweise).replace("\n", "<br>"))
		)


def eingangsrechnung_gebucht(doc, method=None):
	if doc.get("tc_beleg"):
		frappe.db.set_value("TC Beleg", doc.tc_beleg, "status", "Gebucht")


def eingangsrechnung_storniert(doc, method=None):
	if doc.get("tc_beleg"):
		frappe.db.set_value("TC Beleg", doc.tc_beleg, {"status": "Prüfung offen", "purchase_invoice": None})
