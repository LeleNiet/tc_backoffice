"""BO-03: Debitorennummer je Kunde und Firma, für DATEV im Feld der App ERPNext DATEV.

Die Nummer steht in der Kundentabelle „Accounts“ (Party Account, Feld debtor_creditor_number).
Neue Kunden erhalten die nächste freie Nummer ab der Einstellung „Erste Debitorennummer“.
Eine vorhandene Nummer wird nie geändert.
"""

import frappe
from frappe import _

from tc_backoffice.einrichtung.grunddaten import firma

DEBITOR_ENDE = 69999


def naechste_nummer(company: str) -> int:
	start = frappe.db.get_single_value("TC Einstellungen", "debitor_start") or 10000
	vergeben = frappe.db.sql(
		"""select debtor_creditor_number from `tabParty Account`
		where parenttype = 'Customer' and company = %s and ifnull(debtor_creditor_number, '') != ''
		for update""",
		company,
	)
	hoechste = max((int(n) for (n,) in vergeben if str(n).isdigit()), default=start - 1)
	nummer = max(hoechste + 1, start)
	if nummer > DEBITOR_ENDE:
		frappe.throw(_("Der Bereich der Debitorennummern ist erschöpft."))
	return nummer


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
	zeile.debtor_creditor_number = str(naechste_nummer(company))
