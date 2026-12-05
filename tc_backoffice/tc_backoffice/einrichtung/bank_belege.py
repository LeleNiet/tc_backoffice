"""BO-17: Felder an Kontoumsatz und Eingangsrechnung, Prüfung auf doppelte Lieferantenrechnungen.

Nur über die öffentliche Schnittstelle create_custom_fields; wiederholbar.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

FELDER = {
	"Bank Transaction": [
		{
			"fieldname": "tc_zuordnung_section",
			"fieldtype": "Section Break",
			"label": "Zuordnung (Vorschlag)",
			"insert_after": "unallocated_amount",
			"collapsible": 0,
		},
		{
			"fieldname": "tc_zuordnung",
			"fieldtype": "Select",
			"label": "Zuordnung",
			"options": "\nVorschlag\nBetrag weicht ab\nMehrdeutig\nKein Treffer\nGebucht",
			"read_only": 1,
			"allow_on_submit": 1,
			"in_standard_filter": 1,
			"insert_after": "tc_zuordnung_section",
		},
		{
			"fieldname": "tc_vorschlag_typ",
			"fieldtype": "Link",
			"label": "Art",
			"options": "DocType",
			"read_only": 1,
			"allow_on_submit": 1,
			"insert_after": "tc_zuordnung",
		},
		{
			"fieldname": "tc_vorschlag",
			"fieldtype": "Dynamic Link",
			"label": "Vorgeschlagene Rechnung",
			"options": "tc_vorschlag_typ",
			"read_only": 1,
			"allow_on_submit": 1,
			"insert_after": "tc_vorschlag_typ",
		},
		{"fieldname": "tc_zuordnung_column", "fieldtype": "Column Break", "insert_after": "tc_vorschlag"},
		{
			"fieldname": "tc_hinweis",
			"fieldtype": "Small Text",
			"label": "Hinweis zur Zuordnung",
			"read_only": 1,
			"allow_on_submit": 1,
			"insert_after": "tc_zuordnung_column",
		},
		{
			"fieldname": "tc_beleg",
			"fieldtype": "Link",
			"label": "Beleg",
			"options": "TC Beleg",
			"read_only": 1,
			"allow_on_submit": 1,
			"insert_after": "tc_hinweis",
		},
	],
	"Purchase Invoice": [
		{
			"fieldname": "tc_beleg",
			"fieldtype": "Link",
			"label": "Beleg",
			"options": "TC Beleg",
			"read_only": 1,
			"no_copy": 1,
			"insert_after": "bill_date",
		},
		{
			"fieldname": "tc_pruefung_bestaetigt",
			"fieldtype": "Check",
			"label": "Prüfhinweise gesehen",
			"no_copy": 1,
			"depends_on": "eval:doc.tc_beleg",
			"description": "Nur nötig, wenn der Beleg Prüfhinweise hat.",
			"insert_after": "tc_beleg",
		},
	],
}


def einrichten():
	create_custom_fields(FELDER, update=True)
	_aufwandskonto()
	# Doppelte Rechnungsnummer je Lieferant zusätzlich durch ERPNext selbst sperren (Einstellung, kein Code).
	if not frappe.db.get_single_value("Accounts Settings", "check_supplier_invoice_uniqueness"):
		frappe.db.set_single_value("Accounts Settings", "check_supplier_invoice_uniqueness", 1)


def _aufwandskonto():
	"""Vorschlag SKR04 6300, nur wenn noch nichts eingetragen ist."""
	from tc_backoffice.einrichtung.grunddaten import firma

	if frappe.db.get_single_value("TC Einstellungen", "beleg_aufwandskonto"):
		return
	name = frappe.db.get_value(
		"Account", {"company": firma(), "account_number": "6300", "is_group": 0}, "name"
	)
	if name:
		frappe.db.set_single_value("TC Einstellungen", "beleg_aufwandskonto", name)
