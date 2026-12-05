"""BO-24: Jede gebuchte Rechnung als PDF ans Produkt, damit die Geschäftsführung des Trägers sie dort abruft.

Übergeben wird das archivierte PDF (BO-12), also dasselbe, das der Kunde per Mail bekommen hat; fehlt es,
wird es aus der Druckvorlage erzeugt und archiviert. Der Aufruf läuft über die Warteschlange (BO-08) und
ist wiederholbar: Das Produkt legt dieselbe Nummer mit demselben PDF nicht doppelt ab und lehnt eine
geänderte Fassung ab. Rechnungen eines Standorts mit eigener Rechnung (Neben-Abo) gehören zum Mandanten
des Haupt-Abos.
"""

import base64
import hashlib

import frappe
from frappe.utils import now_datetime

from tc_backoffice import produkt
from tc_backoffice.produkt import kundennummer

ART = "rechnung_ablegen"


def mandant_der_rechnung(doc) -> tuple[str, str] | None:
	"""(Kunde, Kundennummer) des Mandanten, zu dem die Rechnung gehört, oder None."""
	kunde = doc.customer
	if doc.get("subscription"):
		abo = frappe.db.get_value("Subscription", doc.subscription, ["tc_abo_art", "tc_haupt_abo"], as_dict=True)
		if abo and abo.tc_abo_art == "Neben-Abo" and abo.tc_haupt_abo:
			kunde = frappe.db.get_value("Subscription", abo.tc_haupt_abo, "party") or kunde
	if not frappe.db.get_value("Customer", kunde, "tc_mandant_id"):
		return None
	nummer = kundennummer(kunde)
	return (kunde, nummer) if nummer else None


def rechnung_gebucht(doc, method=None):
	"""Hook an Sales Invoice.on_submit."""
	mandant = mandant_der_rechnung(doc)
	if not mandant:
		return
	kunde, nummer = mandant
	produkt.auftrag_anlegen(ART, nummer, {"kundennummer": nummer, "rechnung": doc.name}, kunde=kunde)


def pdf(doc) -> bytes:
	"""Das archivierte PDF der Rechnung; fehlt es, aus der Druckvorlage erzeugen und archivieren."""
	from tc_backoffice.rechnungslauf import DRUCKVORLAGE, _archivieren

	datei = frappe.get_all(
		"File",
		filters={"attached_to_doctype": "Sales Invoice", "attached_to_name": doc.name, "file_name": ["like", f"{doc.name}%.pdf"]},
		pluck="name",
		order_by="creation asc",
		limit=1,
	)
	if datei:
		return frappe.get_doc("File", datei[0]).get_content()
	inhalt = frappe.get_print("Sales Invoice", doc.name, DRUCKVORLAGE, as_pdf=True)
	_archivieren(doc, f"{doc.name}.pdf", inhalt)
	return inhalt


def daten(name: str) -> dict:
	from tc_backoffice.abrechnung import cent, monat_von

	doc = frappe.get_doc("Sales Invoice", name)
	if doc.docstatus != 1:
		frappe.throw(f"Rechnung {name} ist nicht gebucht.")
	inhalt = pdf(doc)
	return {
		"nummer": doc.name,
		"art": "rechnungskorrektur" if doc.is_return else "rechnung",
		"datum": str(doc.posting_date),
		"faellig_am": str(doc.due_date) if doc.due_date else None,
		"leistungsmonat": monat_von(doc.from_date) if doc.get("from_date") else None,
		"betrag": f"{cent(doc.grand_total):.2f}",
		"sha256": hashlib.sha256(inhalt).hexdigest(),
		"pdf": base64.b64encode(inhalt).decode(),
	}


def aufruf(n: dict):
	return ("PUT", f"/mandanten/{n['kundennummer']}/rechnungen/{n['rechnung']}", daten(n["rechnung"]))


def abgelegt(auftrag, antwort: dict):
	import json

	name = json.loads(auftrag.nutzlast or "{}").get("rechnung")
	if name and frappe.db.exists("Sales Invoice", name):
		frappe.db.set_value("Sales Invoice", name, "tc_im_produkt_am", now_datetime(), update_modified=False)


def nachholen() -> int:
	"""Planer, täglich: gebuchte Rechnungen, die noch nicht im Produkt liegen und keinen offenen Auftrag haben."""
	anzahl = 0
	for name in frappe.get_all(
		"Sales Invoice",
		filters={"docstatus": 1, "tc_im_produkt_am": ["is", "not set"]},
		pluck="name",
		order_by="posting_date asc",
		limit=500,
	):
		doc = frappe.get_doc("Sales Invoice", name)
		mandant = mandant_der_rechnung(doc)
		if not mandant:
			continue
		if frappe.db.exists("TC Produktauftrag", {"art": ART, "nutzlast": ["like", f'%"rechnung": "{name}"%'], "status": ["in", ["Offen", "Fehler"]]}):
			continue
		rechnung_gebucht(doc)
		anzahl += 1
	produkt._festschreiben()
	return anzahl
