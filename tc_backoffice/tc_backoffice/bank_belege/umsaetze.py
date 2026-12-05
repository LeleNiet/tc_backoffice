"""Kontoumsätze als Bank Transaction anlegen, jeden genau einmal (Dublette über transaction_id)."""

from dataclasses import dataclass
from decimal import Decimal

import frappe

from tc_backoffice.bank_belege.geld import betrag


@dataclass
class Umsatz:
	kennung: str
	datum: str
	betrag: Decimal  # positiv = Eingang, negativ = Ausgang
	waehrung: str
	text: str
	referenz: str = ""
	partner: str = ""
	partner_iban: str = ""


def vorhanden(bank_account: str, kennung: str) -> bool:
	return bool(
		frappe.db.exists(
			"Bank Transaction",
			{"bank_account": bank_account, "transaction_id": kennung, "docstatus": ["<", 2]},
		)
	)


def anlegen(bank_account: str, umsatz: Umsatz) -> str | None:
	"""Legt den Umsatz an und reicht ihn ein (keine Buchung, nur der Auszug). None, wenn schon da."""
	if vorhanden(bank_account, umsatz.kennung):
		return None
	wert = betrag(umsatz.betrag)
	doc = frappe.get_doc(
		{
			"doctype": "Bank Transaction",
			"date": umsatz.datum,
			"bank_account": bank_account,
			"company": frappe.db.get_value("Bank Account", bank_account, "company"),
			"deposit": float(wert) if wert > 0 else 0,
			"withdrawal": float(-wert) if wert < 0 else 0,
			"currency": umsatz.waehrung or "EUR",
			"description": (umsatz.text or "")[:1000],
			"reference_number": (umsatz.referenz or "")[:140],
			"transaction_id": umsatz.kennung,
			"bank_party_name": (umsatz.partner or "")[:140],
			"bank_party_iban": umsatz.partner_iban or "",
		}
	)
	doc.insert(ignore_permissions=True)
	doc.submit()
	return doc.name
