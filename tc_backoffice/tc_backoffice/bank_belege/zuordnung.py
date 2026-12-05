"""Bankabgleich: Zahlungseingänge über die Rechnungsnummer, Kartenzahlungen mit ihrem Beleg.

Die Zuordnung schreibt nur einen Vorschlag an den Kontoumsatz. Gebucht wird erst, wenn ein Mensch
„Vorschlag buchen“ wählt oder im Bankabgleich von ERPNext selbst zuordnet.
"""

import json
import re

import frappe
from frappe import _

from tc_backoffice.bank_belege.freigabe import in_automatik
from tc_backoffice.bank_belege.geld import betrag

TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-/._]{2,}[A-Za-z0-9]")


def kandidaten_aus_text(*texte: str) -> list[str]:
	gesehen = []
	for text in texte:
		for t in TOKEN.findall(text or ""):
			if t.upper() not in gesehen:
				gesehen.append(t.upper())
	return gesehen[:50]


def _treffer(doctype: str, tokens: list[str], company: str, feld: str = "name") -> list[dict]:
	if not tokens:
		return []
	return frappe.get_all(
		doctype,
		filters={feld: ["in", tokens], "docstatus": 1, "company": company, "outstanding_amount": [">", 0]},
		fields=["name", "outstanding_amount", "currency"],
	)


def zuordnen(bt) -> dict:
	"""Ermittelt den Vorschlag für einen Kontoumsatz und schreibt ihn in die Felder tc_*."""
	tokens = kandidaten_aus_text(bt.description, bt.reference_number)
	werte = {
		"tc_vorschlag_typ": None,
		"tc_vorschlag": None,
		"tc_zuordnung": "Kein Treffer",
		"tc_hinweis": None,
	}
	if bt.deposit:
		typ, kandidaten, menge = "Sales Invoice", _treffer("Sales Invoice", tokens, bt.company), bt.deposit
	else:
		typ, menge = "Purchase Invoice", bt.withdrawal
		kandidaten = _treffer("Purchase Invoice", tokens, bt.company) or _treffer(
			"Purchase Invoice", tokens, bt.company, feld="bill_no"
		)
	if len(kandidaten) == 1:
		k = kandidaten[0]
		werte.update(tc_vorschlag_typ=typ, tc_vorschlag=k.name)
		if betrag(k.outstanding_amount) == betrag(menge):
			werte["tc_zuordnung"] = "Vorschlag"
		else:
			werte["tc_zuordnung"] = "Betrag weicht ab"
			werte["tc_hinweis"] = _("Offen {0}, Umsatz {1}.").format(
				betrag(k.outstanding_amount), betrag(menge)
			)
	elif len(kandidaten) > 1:
		werte["tc_zuordnung"] = "Mehrdeutig"
		werte["tc_hinweis"] = ", ".join(k.name for k in kandidaten)
	if bt.transaction_id:
		beleg = frappe.db.get_value("TC Beleg", {"revolut_transaktion": bt.transaction_id}, "name")
		if beleg:
			werte["tc_beleg"] = beleg
			frappe.db.set_value("TC Beleg", beleg, "bank_transaction", bt.name, update_modified=False)
	bt.db_set(werte, update_modified=False)
	return werte


def nach_einreichen(doc, method=None):
	"""Bank Transaction on_submit: für jeden neuen Umsatz, gleich aus welcher Quelle."""
	try:
		zuordnen(doc)
	except Exception:
		frappe.log_error(title=f"TC Zuordnung {doc.name} fehlgeschlagen")


def beleg_verknuepfen(beleg, method=None):
	"""TC Beleg after_insert: Beleg einer Kartenzahlung an den schon vorhandenen Umsatz hängen."""
	if not beleg.revolut_transaktion:
		return
	bt = frappe.db.get_value(
		"Bank Transaction", {"transaction_id": beleg.revolut_transaktion, "docstatus": 1}, "name"
	)
	if bt:
		frappe.db.set_value("Bank Transaction", bt, "tc_beleg", beleg.name, update_modified=False)
		frappe.db.set_value("TC Beleg", beleg.name, "bank_transaction", bt, update_modified=False)


@frappe.whitelist(methods=["POST"])
def vorschlag_buchen(bank_transaction: str) -> str:
	"""Ein Mensch gibt den Vorschlag frei: Zahlung anlegen, buchen und mit dem Umsatz abgleichen."""
	if in_automatik():
		frappe.throw(_("Automatische Abläufe buchen nicht."))
	bt = frappe.get_doc("Bank Transaction", bank_transaction)
	bt.check_permission("write")
	frappe.has_permission("Payment Entry", "submit", throw=True)
	if bt.docstatus != 1 or bt.tc_zuordnung != "Vorschlag" or not bt.tc_vorschlag:
		frappe.throw(_("Für diesen Umsatz gibt es keinen eindeutigen Vorschlag."))
	if betrag(bt.unallocated_amount) <= 0:
		frappe.throw(_("Der Umsatz ist schon vollständig abgeglichen."))
	offen = frappe.db.get_value(
		bt.tc_vorschlag_typ, bt.tc_vorschlag, ["outstanding_amount", "docstatus"], as_dict=True
	)
	menge = bt.deposit or bt.withdrawal
	if not offen or offen.docstatus != 1 or betrag(offen.outstanding_amount) != betrag(menge):
		frappe.throw(_("Der offene Betrag hat sich geändert. Bitte im Bankabgleich zuordnen."))

	from erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool import reconcile_vouchers
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	konto = frappe.db.get_value("Bank Account", bt.bank_account, "account")
	pe = get_payment_entry(bt.tc_vorschlag_typ, bt.tc_vorschlag, party_amount=menge, bank_account=konto)
	pe.bank_account = bt.bank_account
	pe.reference_no = bt.reference_number or bt.transaction_id or bt.name
	pe.reference_date = bt.date
	pe.posting_date = bt.date
	pe.insert()
	pe.submit()
	reconcile_vouchers(
		bt.name, json.dumps([{"payment_doctype": "Payment Entry", "payment_name": pe.name, "amount": menge}])
	)
	frappe.db.set_value("Bank Transaction", bt.name, "tc_zuordnung", "Gebucht", update_modified=False)
	return pe.name
