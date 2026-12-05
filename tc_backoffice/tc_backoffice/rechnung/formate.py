"""Rechnungsformat am Kunden: XRechnung (Standard) oder ZUGFeRD, Käuferreferenz.

Das Feld „Rechnungsformat“ ist die einzige Stelle, die ein Mensch pflegt. Daraus setzt der Hook
die Felder der App European e-Invoice am Kunden (Profil, Käuferreferenz), aus denen jede neue
Rechnung ihre Werte holt.
"""

import frappe
from frappe import _

from tc_backoffice.einrichtung.grunddaten import firma
from tc_backoffice.rechnung.pruefziffern import leitweg_id_gueltig

XRECHNUNG = "XRechnung"
ZUGFERD = "ZUGFeRD"
# Profil der App eu_einvoice je Rechnungsformat. ZUGFeRD im Profil EN 16931 (früher COMFORT):
# volle Norm ohne Erweiterungen, das nehmen die meisten Empfänger an.
PROFIL = {XRECHNUNG: "XRECHNUNG", ZUGFERD: "EN 16931"}


def debitorennummer(doc) -> str | None:
	zeile = next((z for z in doc.get("accounts") or [] if z.company == firma()), None)
	return zeile.get("debtor_creditor_number") if zeile else None


def kunde_pruefen(doc, method=None):
	"""Hook an Customer.validate, nach der Debitorennummer (BO-03)."""
	if "eu_einvoice" not in frappe.get_installed_apps():
		return
	doc.tc_rechnungsformat = doc.get("tc_rechnungsformat") or XRECHNUNG
	if doc.get("tc_leitweg_id"):
		doc.tc_leitweg_id = doc.tc_leitweg_id.strip().upper()
		if not leitweg_id_gueltig(doc.tc_leitweg_id):
			frappe.throw(
				_("Die Leitweg-ID {0} ist ungültig (Aufbau oder Prüfziffer).").format(doc.tc_leitweg_id)
			)
	doc.einvoice_profile = PROFIL[doc.tc_rechnungsformat]
	# Öffentliche Träger: Leitweg-ID, alle anderen: Kundennummer (Debitorennummer) als Käuferreferenz.
	doc.buyer_reference = doc.get("tc_leitweg_id") or debitorennummer(doc) or doc.name
