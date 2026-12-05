"""BO-06: Einrichtung für Rechnungsdruck, Zahlungswege und E-Rechnung. Wiederholbar.

Legt nur Fehlendes an. Werte, die Menschen im Desk ändern dürfen (Zahlungsbedingungen, Druckvorlage
als Standard, Einstellungen der E-Rechnung), werden nur gesetzt, solange sie leer sind.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from tc_backoffice.einrichtung.grunddaten import firma
from tc_backoffice.rechnung.formate import XRECHNUNG, ZUGFERD
from tc_backoffice.rechnung.zahlung import LASTSCHRIFT, UEBERWEISUNG
from tc_backoffice.traeger_complete.doctype.tc_einstellungen.tc_einstellungen import einstellungen

DRUCKVORLAGE = "TC Rechnung"
BANKKONTO = "Geschäftskonto"
ZAHLUNGSBEDINGUNG = {UEBERWEISUNG: "Überweisung", LASTSCHRIFT: "SEPA-Lastschrift"}
ZAHLUNGSART = {UEBERWEISUNG: "Überweisung", LASTSCHRIFT: "SEPA-Lastschrift"}
# Codes aus UNTDID 4461 (Zahlungsart) und UN/ECE Rec. 20 (Einheit), Listen der App eu_einvoice
ZAHLART_LISTE = "urn:cef.eu:names:identifier:Payment"
ZAHLART_CODE = {ZAHLUNGSART[UEBERWEISUNG]: "58", ZAHLUNGSART[LASTSCHRIFT]: "59"}
EINHEIT_LISTE = "urn:cef.eu:names:identifier:Unit"
EINHEIT_CODE = {"Monat": "MON", "UE": "C62", "Nos": "C62"}


def einrichten():
	if "eu_einvoice" not in frappe.get_installed_apps():
		return
	_felder()
	_einstellungen_vorbelegen()
	if not frappe.db.exists("Company", firma()):
		return
	bankkonto_abgleichen()
	_zahlungsarten()
	_zahlungsbedingungen()
	_codes()
	_einstellungen_e_rechnung()
	_druckvorlage_als_standard()


def _felder():
	create_custom_fields(
		{
			"Customer": [
				{
					"fieldname": "tc_rechnungsformat",
					"label": "Rechnungsformat",
					"fieldtype": "Select",
					"options": f"{XRECHNUNG}\n{ZUGFERD}",
					"default": XRECHNUNG,
					"reqd": 1,
					"insert_after": "einvoice_tab",
					"description": "XRechnung: XML-Datei, das PDF liegt der Mail bei. ZUGFeRD: PDF mit eingebetteten Daten.",
				},
				{
					"fieldname": "tc_leitweg_id",
					"label": "Leitweg-ID",
					"fieldtype": "Data",
					"insert_after": "tc_rechnungsformat",
					"description": "Nur öffentliche Träger. Leer: Die Kundennummer ist die Käuferreferenz.",
				},
				{
					"fieldname": "tc_mandatsreferenz",
					"label": "Mandatsreferenz",
					"fieldtype": "Data",
					"insert_after": "tc_zahlungsweg",
					"depends_on": f"eval:doc.tc_zahlungsweg=='{LASTSCHRIFT}'",
					"description": "Ohne Mandatsreferenz bleibt die Rechnung eine Überweisung.",
				},
				{
					"fieldname": "tc_mandat_iban",
					"label": "IBAN des Mandats",
					"fieldtype": "Data",
					"insert_after": "tc_mandatsreferenz",
					"depends_on": f"eval:doc.tc_zahlungsweg=='{LASTSCHRIFT}'",
				},
			],
			"Sales Invoice": [
				{
					"fieldname": "tc_zahlung_section",
					"label": "Zahlungsweg",
					"fieldtype": "Section Break",
					"insert_after": "payment_schedule",
					"collapsible": 1,
				},
				{
					"fieldname": "tc_lastschrift",
					"label": "SEPA-Lastschrift",
					"fieldtype": "Check",
					"read_only": 1,
					"no_copy": 1,
					"print_hide": 1,
					"insert_after": "tc_zahlung_section",
				},
				{
					"fieldname": "tc_mandatsreferenz",
					"label": "Mandatsreferenz",
					"fieldtype": "Data",
					"read_only": 1,
					"no_copy": 1,
					"print_hide": 1,
					"insert_after": "tc_lastschrift",
					"depends_on": "tc_lastschrift",
				},
				{
					"fieldname": "tc_einzugstag",
					"label": "Einzugstag",
					"fieldtype": "Date",
					"read_only": 1,
					"no_copy": 1,
					"print_hide": 1,
					"insert_after": "tc_mandatsreferenz",
					"depends_on": "tc_lastschrift",
				},
			],
		},
		update=True,
	)
	# Profil und Käuferreferenz der App eu_einvoice folgen dem Rechnungsformat (rechnung.formate).
	for feld in ("einvoice_profile", "buyer_reference"):
		make_property_setter("Customer", feld, "read_only", 1, "Check", validate_fields_for_doctype=False)
	make_property_setter(
		"Customer",
		"buyer_reference",
		"description",
		"Wird aus Leitweg-ID oder Kundennummer gesetzt.",
		"Small Text",
		validate_fields_for_doctype=False,
	)


EINSTELLUNGEN_FELDER = (
	"zahlung_iban",
	"zahlung_bic",
	"zahlung_bank",
	"zahlungsziel_tage",
	"glaeubiger_id",
	"lastschrift_vorlauf_tage",
)


def _einstellungen_vorbelegen():
	"""Auf Sites, die TC Einstellungen schon vor BO-06 hatten, stehen die neuen Felder nicht in der
	Datenbank. Einmalig (solange die IBAN fehlt) die Vorgaben eintragen, auch die freiwillige BIC."""
	if frappe.db.get_single_value("TC Einstellungen", "zahlung_iban"):
		return
	meta = frappe.get_meta("TC Einstellungen")
	for feld in EINSTELLUNGEN_FELDER:
		df = meta.get_field(feld)
		if df and df.default and frappe.db.get_single_value("TC Einstellungen", feld) in (None, ""):
			frappe.db.set_single_value("TC Einstellungen", feld, frappe.utils.cast(df.fieldtype, df.default))
	frappe.clear_document_cache("TC Einstellungen", "TC Einstellungen")


def _bank_konto_hauptbuch() -> str | None:
	return frappe.db.get_value(
		"Account",
		{"company": firma(), "account_type": "Bank", "is_group": 0, "disabled": 0},
		"name",
		order_by="account_number asc",
	)


def bankkonto_abgleichen(e=None):
	"""Bank und Bankkonto der Firma aus den Einstellungen anlegen oder nachziehen (IBAN, BIC, Bank).

	`e`: die gerade gespeicherten Einstellungen; der Cache ist in on_update noch alt.
	"""
	if not frappe.db.exists("Company", firma()):
		return
	hauptbuch = _bank_konto_hauptbuch()
	if not hauptbuch:
		return
	e = e or einstellungen()
	bank_name = e.zahlung_bank or "Hausbank"
	if not frappe.db.exists("Bank", bank_name):
		frappe.get_doc({"doctype": "Bank", "bank_name": bank_name, "swift_number": e.zahlung_bic}).insert(
			ignore_permissions=True
		)
	elif e.zahlung_bic and frappe.db.get_value("Bank", bank_name, "swift_number") != e.zahlung_bic:
		frappe.db.set_value("Bank", bank_name, "swift_number", e.zahlung_bic)

	name = frappe.db.get_value(
		"Bank Account", {"company": firma(), "account": hauptbuch, "is_company_account": 1}, "name"
	)
	if not name:
		frappe.get_doc(
			{
				"doctype": "Bank Account",
				"account_name": BANKKONTO,
				"bank": bank_name,
				"account": hauptbuch,
				"company": firma(),
				"is_company_account": 1,
				"is_default": 1,
				"iban": e.zahlung_iban,
			}
		).insert(ignore_permissions=True)
		return
	konto = frappe.get_doc("Bank Account", name)
	if konto.iban != e.zahlung_iban or konto.bank != bank_name:
		konto.iban = e.zahlung_iban
		konto.bank = bank_name
		konto.save(ignore_permissions=True)


def _zahlungsarten():
	hauptbuch = _bank_konto_hauptbuch()
	for art in ZAHLUNGSART.values():
		if not frappe.db.exists("Mode of Payment", art):
			frappe.get_doc({"doctype": "Mode of Payment", "mode_of_payment": art, "type": "Bank"}).insert(
				ignore_permissions=True
			)
		mop = frappe.get_doc("Mode of Payment", art)
		if hauptbuch and not any(z.company == firma() for z in mop.accounts):
			if mop.type != "Bank":
				mop.type = "Bank"
			mop.append("accounts", {"company": firma(), "default_account": hauptbuch})
			mop.save(ignore_permissions=True)


def _zahlungsbedingungen():
	e = einstellungen()
	tage = {UEBERWEISUNG: e.zahlungsziel_tage, LASTSCHRIFT: e.lastschrift_vorlauf_tage}
	for art, vorlage in ZAHLUNGSBEDINGUNG.items():
		if frappe.db.exists("Payment Terms Template", vorlage):
			continue
		begriff = f"{vorlage} {tage[art]} Tage"
		if not frappe.db.exists("Payment Term", begriff):
			frappe.get_doc(
				{
					"doctype": "Payment Term",
					"payment_term_name": begriff,
					"invoice_portion": 100,
					"due_date_based_on": "Day(s) after invoice date",
					"credit_days": tage[art],
					"mode_of_payment": ZAHLUNGSART[art],
				}
			).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "Payment Terms Template",
				"template_name": vorlage,
				"terms": [
					{
						"payment_term": begriff,
						"invoice_portion": 100,
						"due_date_based_on": "Day(s) after invoice date",
						"credit_days": tage[art],
						"mode_of_payment": ZAHLUNGSART[art],
					}
				],
			}
		).insert(ignore_permissions=True)


def _code_zuordnen(liste: str, code: str, doctype: str, name: str):
	from erpnext.edi.doctype.code_list.code_list import resolve_code_list

	code_list = resolve_code_list(liste)
	if not code_list or not frappe.db.exists(doctype, name):
		return
	common = frappe.db.get_value("Common Code", {"code_list": code_list, "common_code": code}, "name")
	if not common:
		return
	doc = frappe.get_doc("Common Code", common)
	if any(z.link_doctype == doctype and z.link_name == name for z in doc.applies_to):
		return
	doc.append("applies_to", {"link_doctype": doctype, "link_name": name})
	doc.save(ignore_permissions=True)


def _codes():
	for art, code in ZAHLART_CODE.items():
		_code_zuordnen(ZAHLART_LISTE, code, "Mode of Payment", art)
	for uom, code in EINHEIT_CODE.items():
		_code_zuordnen(EINHEIT_LISTE, code, "UOM", uom)


def _einstellungen_e_rechnung():
	"""Beim ersten Lauf: Fehler der Formatprüfung zeigen, ohne das Speichern zu sperren, und das
	XRechnung-XML beim Buchen anhängen. Danach gilt, was im Desk eingestellt ist."""
	s = frappe.get_single("E Invoice Settings")
	if s.error_action_on_save or s.error_action_on_submit:
		return
	s.error_action_on_save = "Warning Message"
	s.error_action_on_submit = "Warning Message"
	s.auto_attach_xml = 1
	s.save(ignore_permissions=True)


def _druckvorlage_als_standard():
	if not frappe.db.exists("Print Format", DRUCKVORLAGE):
		return
	if frappe.get_meta("Sales Invoice").default_print_format:
		return
	make_property_setter(
		"Sales Invoice", None, "default_print_format", DRUCKVORLAGE, "Data", for_doctype=True
	)
