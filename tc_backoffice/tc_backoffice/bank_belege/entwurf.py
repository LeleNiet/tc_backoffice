"""Entwurf einer Eingangsrechnung aus einem geprüften TC Beleg. Immer Entwurf, nie gebucht."""

from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from tc_backoffice.bank_belege.geld import CENT, betrag

# Vorsteuerkonten SKR04 je Steuersatz (Vorschlag, mit dem Steuerberater abzustimmen)
VORSTEUER = {Decimal("19"): "1406", Decimal("7"): "1401"}


def vorsteuerkonto(company: str, satz: Decimal) -> str:
	nummer = VORSTEUER.get(satz)
	name = nummer and frappe.db.get_value(
		"Account", {"company": company, "account_number": nummer, "is_group": 0}, "name"
	)
	if not name:
		frappe.throw(_("Für den Steuersatz {0} % gibt es kein Vorsteuerkonto.").format(satz))
	return name


def _zeilen(beleg) -> list[dict]:
	zeilen = []
	for p in beleg.positionen or []:
		netto = betrag(p.betrag) or Decimal("0")
		menge = Decimal(repr(float(p.menge or 0)))
		einzel = betrag(p.einzelpreis)
		if menge and einzel is not None and betrag(menge * einzel) == netto:
			qty, rate = menge, einzel
		else:
			qty, rate = Decimal("1"), netto
		zeilen.append(
			{
				"beschreibung": p.beschreibung,
				"qty": qty,
				"rate": rate,
				"netto": netto,
				"satz": Decimal(repr(float(p.steuersatz or 0))),
			}
		)
	if not zeilen:
		netto = betrag(beleg.netto) or Decimal("0")
		steuer = betrag(beleg.steuer) or Decimal("0")
		satz = (
			(steuer * 100 / netto).quantize(Decimal("1"), rounding=ROUND_HALF_UP) if netto else Decimal("0")
		)
		zeilen.append(
			{
				"beschreibung": _("Rechnung {0}").format(beleg.rechnungsnummer or ""),
				"qty": Decimal("1"),
				"rate": netto,
				"netto": netto,
				"satz": satz,
			}
		)
	return zeilen


def steuern_je_satz(beleg, zeilen) -> dict[Decimal, Decimal]:
	"""Steuer je Satz; bei einem Satz genau der Betrag des Belegs, sonst centgenau gerundet je Satz."""
	netto_je_satz = defaultdict(Decimal)
	for z in zeilen:
		if z["satz"]:
			netto_je_satz[z["satz"]] += z["netto"]
	if len(netto_je_satz) == 1:
		return {next(iter(netto_je_satz)): betrag(beleg.steuer) or Decimal("0")}
	return {s: (n * s / 100).quantize(CENT, rounding=ROUND_HALF_UP) for s, n in netto_je_satz.items()}


def anlegen(beleg) -> str:
	if beleg.purchase_invoice and frappe.db.exists("Purchase Invoice", beleg.purchase_invoice):
		return beleg.purchase_invoice
	if not beleg.supplier:
		frappe.throw(_("Bitte zuerst den Lieferanten wählen."))
	if beleg.dublette:
		frappe.throw(_("Die Rechnungsnummer gibt es beim Lieferanten schon: {0}.").format(beleg.dublette))
	konto = beleg.aufwandskonto or frappe.get_cached_value(
		"Company", beleg.company, "default_expense_account"
	)
	if not konto:
		frappe.throw(_("Bitte ein Aufwandskonto wählen."))
	zeilen = _zeilen(beleg)
	pi = frappe.new_doc("Purchase Invoice")
	pi.update(
		{
			"company": beleg.company,
			"supplier": beleg.supplier,
			"bill_no": beleg.rechnungsnummer,
			"bill_date": beleg.datum,
			"posting_date": nowdate(),
			"set_posting_time": 1,
			"currency": beleg.waehrung or "EUR",
			"disable_rounded_total": 1,
			"tc_beleg": beleg.name,
			"remarks": _("Aus Beleg {0}").format(beleg.name),
		}
	)
	if beleg.faellig and (not beleg.datum or getdate(beleg.faellig) >= getdate(beleg.datum)):
		pi.due_date = beleg.faellig
	for z in zeilen:
		pi.append(
			"items",
			{
				"item_name": (z["beschreibung"] or "-")[:140],
				"description": z["beschreibung"],
				"qty": float(z["qty"]),
				"rate": float(z["rate"]),
				"uom": "Nos",
				"stock_uom": "Nos",
				"conversion_factor": 1,
				"expense_account": konto,
			},
		)
	for satz, steuer in steuern_je_satz(beleg, zeilen).items():
		pi.append(
			"taxes",
			{
				"charge_type": "Actual",
				"category": "Total",
				"add_deduct_tax": "Add",
				"account_head": vorsteuerkonto(beleg.company, satz),
				"description": _("Vorsteuer {0} %").format(satz),
				"tax_amount": float(steuer),
			},
		)
	pi.insert()
	if betrag(pi.grand_total) != betrag(beleg.brutto):
		frappe.msgprint(
			_("Achtung: Der Entwurf ergibt {0}, der Beleg nennt {1}.").format(
				betrag(pi.grand_total), betrag(beleg.brutto)
			),
			indicator="orange",
		)
	if beleg.datei:
		frappe.get_doc(
			{
				"doctype": "File",
				"file_url": beleg.datei,
				"attached_to_doctype": "Purchase Invoice",
				"attached_to_name": pi.name,
				"is_private": 1,
			}
		).insert(ignore_permissions=True)
	return pi.name
