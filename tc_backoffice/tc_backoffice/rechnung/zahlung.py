"""Zahlungsweg je Kunde und Rechnung: Überweisung mit GiroCode oder SEPA-Lastschrift mit Ankündigung.

- Am Kunden: Zahlungsweg, bei Lastschrift Mandatsreferenz und IBAN des Mandats (das Mandatsverzeichnis
  mit Revolut baut BO-16 und füllt diese Felder).
- An der Rechnung: beim Speichern werden Lastschrift, Mandatsreferenz und Einzugstag festgehalten.
  Damit ist die Rechnung die Ankündigung (Pre-Notification) mit Betrag, Einzugstag, Mandatsreferenz
  und Gläubiger-ID.
- In der E-Rechnung: bei Lastschrift ergänzt der Hook after_einvoice_generation der App eu_einvoice
  Mandatsreferenz (BT-89), Gläubiger-ID (BT-90) und belastetes Konto (BT-91); bei Überweisung die
  Rechnungsnummer als Verwendungszweck (BT-83).
"""

import base64
import io

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate

from tc_backoffice.rechnung.pruefziffern import glaeubiger_id_gueltig, iban_gueltig, ohne_leerzeichen
from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import einstellungen

UEBERWEISUNG = "Überweisung"
# Werte des Feldes tc_zahlungsweg am Kunden (angelegt in BO-08, einrichtung/produkt.py)
LASTSCHRIFT = "Lastschrift"
MINDEST_VORLAUF = 2


# --- Einstellungen ---------------------------------------------------------------------------


def einstellungen_pruefen(doc, method=None):
	"""Hook an TC Einstellungen.validate."""
	if doc.get("zahlung_iban"):
		doc.zahlung_iban = ohne_leerzeichen(doc.zahlung_iban)
		if not iban_gueltig(doc.zahlung_iban):
			frappe.throw(_("Die IBAN {0} ist ungültig.").format(doc.zahlung_iban))
	if doc.get("zahlung_bic"):
		doc.zahlung_bic = ohne_leerzeichen(doc.zahlung_bic)
	if doc.get("glaeubiger_id"):
		doc.glaeubiger_id = ohne_leerzeichen(doc.glaeubiger_id)
		if not glaeubiger_id_gueltig(doc.glaeubiger_id):
			frappe.throw(_("Die Gläubiger-ID {0} ist ungültig.").format(doc.glaeubiger_id))
	if doc.get("lastschrift_vorlauf_tage") is not None and doc.lastschrift_vorlauf_tage < MINDEST_VORLAUF:
		frappe.throw(
			_("Der Einzug darf frühestens {0} Kalendertage nach der Rechnung liegen.").format(MINDEST_VORLAUF)
		)
	if doc.get("zahlungsziel_tage") is not None and doc.zahlungsziel_tage < 0:
		frappe.throw(_("Das Zahlungsziel darf nicht negativ sein."))


def einstellungen_uebernehmen(doc, method=None):
	"""Hook an TC Einstellungen.on_update: Bankverbindung in das Bankkonto der Firma übernehmen."""
	from tc_backoffice.einrichtung import rechnung

	rechnung.bankkonto_abgleichen(doc)


def empfaenger() -> str:
	from tc_backoffice.einrichtung.grunddaten import firma

	return (einstellungen().get("zahlung_empfaenger") or firma()).strip()


# --- Kunde -----------------------------------------------------------------------------------


def kunde_zahlungsweg(doc, method=None):
	"""Hook an Customer.validate: Zahlungsbedingung passend zum Zahlungsweg vorschlagen."""
	from tc_backoffice.einrichtung.rechnung import ZAHLUNGSBEDINGUNG

	doc.tc_zahlungsweg = doc.get("tc_zahlungsweg") or UEBERWEISUNG
	if doc.get("tc_mandat_iban"):
		doc.tc_mandat_iban = ohne_leerzeichen(doc.tc_mandat_iban)
		if not iban_gueltig(doc.tc_mandat_iban):
			frappe.throw(_("Die IBAN des Mandats {0} ist ungültig.").format(doc.tc_mandat_iban))
	unsere = set(ZAHLUNGSBEDINGUNG.values())
	gewuenscht = ZAHLUNGSBEDINGUNG[doc.tc_zahlungsweg]
	# Eine von Hand gewählte fremde Zahlungsbedingung bleibt stehen.
	if (not doc.payment_terms or doc.payment_terms in unsere) and frappe.db.exists(
		"Payment Terms Template", gewuenscht
	):
		doc.payment_terms = gewuenscht


# --- Rechnung --------------------------------------------------------------------------------


def lastschrift(doc) -> bool:
	return bool(doc.get("tc_lastschrift"))


def rechnung_zahlungsweg(doc, method=None):
	"""Hook an Sales Invoice.before_validate: Lastschrift und Einzugstag festhalten.

	Nur Entwürfe werden angepasst; gebucht ist gebucht. Eine Rechnungskorrektur wird nie eingezogen.
	"""
	if doc.docstatus != 0:
		return
	kunde = (
		frappe.db.get_value("Customer", doc.customer, ["tc_zahlungsweg", "tc_mandatsreferenz"], as_dict=True)
		or frappe._dict()
	)
	ist_lastschrift = (
		kunde.tc_zahlungsweg == LASTSCHRIFT
		and bool(kunde.tc_mandatsreferenz)
		and not doc.get("is_return")
		and bool(einstellungen().get("glaeubiger_id"))
	)
	doc.tc_lastschrift = 1 if ist_lastschrift else 0
	doc.tc_mandatsreferenz = kunde.tc_mandatsreferenz if ist_lastschrift else None
	doc.tc_einzugstag = (
		add_days(getdate(doc.posting_date), einstellungen().lastschrift_vorlauf_tage or 5)
		if ist_lastschrift
		else None
	)


def einvoice_ergaenzen(doc, method=None, einvoice=None):
	"""Hook after_einvoice_generation der App eu_einvoice (öffentliche Schnittstelle, kein Eingriff)."""
	if einvoice is None:
		return
	settlement = einvoice.trade.settlement
	if lastschrift(doc):
		mandat_iban = frappe.db.get_value("Customer", doc.customer, "tc_mandat_iban")
		settlement.creditor_reference_id = einstellungen().glaeubiger_id
		for means in settlement.payment_means.children:
			# BR-DE-25-b: bei Lastschrift keine Überweisungsangaben (BG-17, BG-18)
			means.payee_account.iban = None
			means.payee_account.account_name = None
			means.payee_institution.bic = None
			if mandat_iban:
				means.payer_account.iban = mandat_iban
		if not settlement.terms.children:
			from drafthorse.models.payment import PaymentTerms

			settlement.terms.add(PaymentTerms())
		for term in settlement.terms.children:
			term.debit_mandate_id = doc.tc_mandatsreferenz
	elif not doc.get("is_return"):
		settlement.payment_reference = doc.name


# --- GiroCode --------------------------------------------------------------------------------


def zahlbetrag(doc) -> float:
	"""Offener Betrag, auf Cent gerundet; vor dem Buchen der Gesamtbetrag abzüglich Anzahlungen."""
	betrag = doc.outstanding_amount if doc.docstatus == 1 else flt(doc.grand_total) - flt(doc.total_advance)
	return flt(betrag, 2)


def girocode_text(doc) -> str | None:
	"""Inhalt des GiroCodes nach EPC069-12 Version 002 (SEPA Credit Transfer).

	Keiner bei Lastschrift, Rechnungskorrektur, anderer Währung als Euro oder ohne offenen Betrag.
	"""
	if lastschrift(doc) or doc.get("is_return") or doc.currency != "EUR":
		return None
	betrag = zahlbetrag(doc)
	if betrag < 0.01 or betrag > 999999999.99:
		return None
	e = einstellungen()
	iban = ohne_leerzeichen(e.zahlung_iban)
	if not iban:
		return None
	zeilen = [
		"BCD",
		"002",
		"1",  # UTF-8
		"SCT",
		ohne_leerzeichen(e.zahlung_bic),
		empfaenger()[:70],
		iban,
		f"EUR{betrag:.2f}",
		"",  # Zweck
		"",  # strukturierte Referenz
		f"Rechnung {doc.name}"[:140],
	]
	return "\n".join(zeilen)


def girocode_png(doc) -> bytes | None:
	import pyqrcode

	text = girocode_text(doc)
	if not text:
		return None
	code = pyqrcode.create(text, error="M", encoding="utf-8")
	puffer = io.BytesIO()
	code.png(puffer, scale=4, quiet_zone=4)
	return puffer.getvalue()


def girocode_bild(doc) -> str:
	"""Für die Druckvorlage: GiroCode als data-URL, leer, wenn keiner gedruckt wird."""
	png = girocode_png(doc)
	return "data:image/png;base64," + base64.b64encode(png).decode() if png else ""


def zahlungsangaben(doc) -> dict:
	"""Für die Druckvorlage: alles, was der Zahlungsblock braucht."""
	e = einstellungen()
	iban = ohne_leerzeichen(e.zahlung_iban)
	return frappe._dict(
		lastschrift=lastschrift(doc),
		gutschrift=bool(doc.get("is_return")),
		betrag=zahlbetrag(doc),
		einzugstag=doc.get("tc_einzugstag"),
		mandatsreferenz=doc.get("tc_mandatsreferenz"),
		glaeubiger_id=e.glaeubiger_id,
		empfaenger=empfaenger(),
		iban=" ".join(iban[i : i + 4] for i in range(0, len(iban), 4)),
		bic=e.zahlung_bic,
		bank=e.zahlung_bank,
		girocode=girocode_bild(doc),
	)
