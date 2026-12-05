"""BO-03: Debitorennummer je Kunde und Firma, für DATEV im Feld der App ERPNext DATEV.

Die Nummer steht in der Kundentabelle „Accounts“ (Party Account, Feld debtor_creditor_number).
Neue Kunden erhalten eine zufällige freie Nummer zwischen der Einstellung „Erste Debitorennummer“
und 69999 (Entscheidung 5.12.2026, tc_backoffice.nummern). Eine vorhandene Nummer wird nie geändert.
"""

import frappe

from tc_backoffice.einrichtung.grunddaten import firma

DEBITOR_ENDE = 69999


def vergeben(doc, method=None):
	"""Hook an Customer.validate: fehlende Debitorennummer der eigenen Firma setzen."""
	company = firma()
	if not company or not frappe.db.exists("Company", company):
		return
	zeile = next((z for z in doc.get("accounts") or [] if z.company == company), None)
	if zeile and zeile.get("debtor_creditor_number"):
		return
	if not zeile:
		zeile = doc.append(
			"accounts",
			{
				"company": company,
				"account": frappe.get_cached_value("Company", company, "default_receivable_account"),
			},
		)
	from tc_backoffice.nummern import zufaellige_kundennummer

	zeile.debtor_creditor_number = str(doc.get("tc_kundennummer") or zufaellige_kundennummer(company))
