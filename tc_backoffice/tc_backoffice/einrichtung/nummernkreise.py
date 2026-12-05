"""Nummernkreise (Entscheidung 5.12.2026, docs/BETRIEB.md „Nummernkreise“).

Kurze, einheitliche Nummern; Kunden sollen daraus nicht ablesen, wie viele Belege es gibt.
Externe Serien zählen je Jahr (.YY.) und beginnen jedes Jahr bei einem zufälligen Startwert
zwischen 100000 und 500000 (tc_backoffice.nummern.startwerte_setzen). Interne Serien beginnen bei 1.

Eingestellt wird nur über Property Setter und Einstellungen, nie im Code fremder Apps.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

# Rechnungen: Entwurf mit vorläufiger Nummer, RE/RK erst beim Buchen (tc_backoffice.nummern)
ENTWURF = "ENTW-.#####"
RECHNUNG = "RE-.YY.-.######"
KORREKTUR = "RK-.YY.-.######"

# Beleg mit Feld naming_series → Serie
SERIEN = {
	"Sales Invoice": ENTWURF,
	"Quotation": "AN-.YY.-.######",
	"Sales Order": "AU-.YY.-.######",
	"Delivery Note": "LF-.YY.-.######",
	"Dunning": "MA-.YY.-.######",
	"Payment Entry": "ZE-.YY.-.######",
	"CRM Deal": "CRM-DEAL-.YY.-.#####",
}

# Beleg ohne Auswahl der Serie → Benennungsregel des DocTypes
REGELN = {
	"Subscription": "AB-.YY.-.######",
	"HD Ticket": "TK-.YY.-.######",
	"Customer": "format:KD-{tc_kundennummer}",
}

# Externe Serien mit zufälligem Startwert: Präfix vor der Zahl, je Jahr oder einmal.
# Eigene DocTypes (Vertrag, Mandat, Lastschrift) tragen ihre Regel im eigenen JSON.
JE_JAHR = ("RE-", "RK-", "AN-", "AU-", "LF-", "MA-", "AB-", "TK-", "LS-")
EINMAL = ("VTR-", "MAN-")

FELDER = {
	"Customer": [
		dict(
			fieldname="tc_kundennummer",
			label="Kundennummer",
			fieldtype="Data",
			read_only=1,
			unique=1,
			no_copy=1,
			in_standard_filter=1,
			insert_after="customer_name",
			description="Debitorennummer (zufällig 10000 bis 69999), im Produkt und in DATEV ohne „KD-“.",
		)
	]
}


def einrichten():
	create_custom_fields(FELDER, ignore_validate=True)
	for doctype, serie in SERIEN.items():
		if not frappe.db.exists("DocType", doctype):
			continue
		optionen = serie if doctype != "Sales Invoice" else "\n".join((ENTWURF, RECHNUNG, KORREKTUR))
		_setzen(doctype, "naming_series", "options", optionen, "Text")
		_setzen(doctype, "naming_series", "default", serie, "Text")
	for doctype, regel in REGELN.items():
		if not frappe.db.exists("DocType", doctype):
			continue
		_setzen(doctype, None, "autoname", regel, "Data")
		_setzen(doctype, None, "naming_rule", "Expression", "Data")
	frappe.db.set_single_value("Selling Settings", "cust_master_name", "Auto Name")
	frappe.db.set_default("cust_master_name", "Auto Name")
	from tc_backoffice.nummern import startwerte_setzen

	startwerte_setzen()


def _setzen(doctype: str, feld: str | None, eigenschaft: str, wert: str, art: str):
	filter_ = {"doc_type": doctype, "property": eigenschaft, "field_name": feld or ("", None)}
	if feld is None:
		vorhanden = frappe.db.get_value(
			"Property Setter", {"doc_type": doctype, "property": eigenschaft, "doctype_or_field": "DocType"}, "value"
		)
	else:
		vorhanden = frappe.db.get_value("Property Setter", filter_, "value")
	if vorhanden == wert:
		return
	make_property_setter(
		doctype,
		feld,
		eigenschaft,
		wert,
		art,
		for_doctype=feld is None,
		validate_fields_for_doctype=False,
	)
	frappe.clear_cache(doctype=doctype)
