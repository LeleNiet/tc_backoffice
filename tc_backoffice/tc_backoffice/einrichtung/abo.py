"""BO-07: Abo-Modul einrichten: Felder am Abo, feste Einstellungen, Pläne Grundgebühr und Platzhalter."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from tc_backoffice import abo
from tc_backoffice.einrichtung import grunddaten

FELDER = {
	"Subscription": [
		{"fieldname": "tc_abschnitt", "fieldtype": "Section Break", "label": "Träger Complete", "insert_after": "cancelation_date", "collapsible": 0},
		{"fieldname": "tc_abo_art", "fieldtype": "Select", "label": "Art", "options": f"{abo.HAUPT}\n{abo.NEBEN}", "default": abo.HAUPT, "reqd": 1, "in_standard_filter": 1, "set_only_once": 1, "insert_after": "tc_abschnitt"},
		{"fieldname": "tc_haupt_abo", "fieldtype": "Link", "label": "Haupt-Abo", "options": "Subscription", "depends_on": f"eval:doc.tc_abo_art=='{abo.NEBEN}'", "mandatory_depends_on": f"eval:doc.tc_abo_art=='{abo.NEBEN}'", "set_only_once": 1, "insert_after": "tc_abo_art"},
		{"fieldname": "tc_paket", "fieldtype": "Select", "label": "Paket", "options": "\n" + "\n".join(abo.PAKETE), "in_list_view": 1, "in_standard_filter": 1, "read_only_depends_on": f"eval:doc.tc_abo_art=='{abo.NEBEN}'", "insert_after": "tc_haupt_abo", "description": "Gespiegelt aus dem Produkt; ein Neben-Abo übernimmt es vom Haupt-Abo."},
		{"fieldname": "tc_vertragsbeginn", "fieldtype": "Date", "label": "Vertragsbeginn", "set_only_once": 1, "insert_after": "tc_paket", "description": "Wirklicher Beginn. Das Abo selbst beginnt am Monatsersten."},
		{"fieldname": "tc_spalte_1", "fieldtype": "Column Break", "insert_after": "tc_vertragsbeginn"},
		{"fieldname": "tc_laufzeit", "fieldtype": "Select", "label": "Laufzeit", "options": f"{abo.MONAT}\n{abo.JAHR}", "default": abo.MONAT, "in_standard_filter": 1, "read_only_depends_on": f"eval:doc.tc_abo_art=='{abo.NEBEN}'", "insert_after": "tc_spalte_1"},
		{"fieldname": "tc_laufzeitbeginn", "fieldtype": "Date", "label": "Laufzeitbeginn", "read_only": 1, "depends_on": f"eval:doc.tc_laufzeit=='{abo.JAHR}'", "insert_after": "tc_laufzeit"},
		{"fieldname": "tc_laufzeitende", "fieldtype": "Date", "label": "Laufzeitende", "read_only": 1, "depends_on": f"eval:doc.tc_laufzeit=='{abo.JAHR}'", "insert_after": "tc_laufzeitbeginn"},
		{"fieldname": "tc_nachlass", "fieldtype": "Percent", "label": "Nachlass auf UE (bei Vertragsschluss)", "read_only": 1, "depends_on": f"eval:doc.tc_laufzeit=='{abo.JAHR}'", "insert_after": "tc_laufzeitende"},
		{"fieldname": "tc_nicht_verlaengern", "fieldtype": "Check", "label": "Nicht verlängern (ab Laufzeitende Monatsvertrag)", "depends_on": f"eval:doc.tc_laufzeit=='{abo.JAHR}' && doc.tc_abo_art=='{abo.HAUPT}'", "insert_after": "tc_nachlass"},
		{"fieldname": "tc_spalte_2", "fieldtype": "Column Break", "insert_after": "tc_nicht_verlaengern"},
		{"fieldname": "tc_kuendigung_eingang", "fieldtype": "Date", "label": "Kündigung eingegangen am", "read_only": 1, "insert_after": "tc_spalte_2"},
		{"fieldname": "tc_kuendigung_zum", "fieldtype": "Date", "label": "Gekündigt zum", "read_only": 1, "in_list_view": 1, "insert_after": "tc_kuendigung_eingang"},
	]
}

# Feste Einstellungen sichtbar machen: Vorgabe und schreibgeschützt (durchgesetzt in tc_backoffice.abo)
EIGENSCHAFTEN = [
	("generate_new_invoices_past_due_date", "default", "1", "Text"),
	("generate_new_invoices_past_due_date", "read_only", "1", "Check"),
	("submit_invoice", "default", "0", "Text"),
	("submit_invoice", "read_only", "1", "Check"),
	("apply_additional_discount", "default", "Net Total", "Text"),
	("apply_additional_discount", "read_only", "1", "Check"),
	("follow_calendar_months", "read_only", "1", "Check"),
	("cancel_at_period_end", "read_only", "1", "Check"),
	("generate_invoice_at", "read_only", "1", "Check"),
	("end_date", "read_only", "1", "Check"),
	("start_date", "read_only", "1", "Check"),
	("plans", "reqd", "0", "Check"),  # die App setzt Grundgebühr oder Platzhalter
]


def einrichten():
	create_custom_fields(FELDER, update=True)
	for feld, eigenschaft, wert, art in EIGENSCHAFTEN:
		make_property_setter("Subscription", feld, eigenschaft, wert, art, validate_fields_for_doctype=False)
	_abo_einstellungen()
	_platzhalter_artikel()
	_plaene()


def _abo_einstellungen():
	doc = frappe.get_single("Subscription Settings")
	if any(doc.get(f) != w for f, w in abo.FEST_GLOBAL.items()):
		doc.save(ignore_permissions=True)  # der Hook setzt die festen Werte


def _platzhalter_artikel():
	if frappe.db.exists("Item", abo.PLATZHALTER_ARTIKEL):
		return
	frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": abo.PLATZHALTER_ARTIKEL,
			"item_name": "Platzhalter (wird vor dem Buchen entfernt)",
			"item_group": grunddaten.ARTIKELGRUPPE,
			"stock_uom": "Monat",
			"is_stock_item": 0,
			"include_item_in_manufacturing": 0,
			"is_sales_item": 1,
			"is_purchase_item": 0,
			"item_defaults": [{"company": grunddaten.firma(), "income_account": grunddaten.konto("4402")}],
		}
	).insert(ignore_permissions=True)


def _plaene():
	plaene = [
		# Höhe der Grundgebühr aus der Preisliste: geändert wird sie über die Preisänderung mit zweiter Person
		{"plan_name": abo.PLAN_GRUNDGEBUEHR, "item": abo.GRUNDGEBUEHR_ARTIKEL, "price_determination": "Based On Price List", "price_list": grunddaten.PREISLISTE},
		{"plan_name": abo.PLAN_PLATZHALTER, "item": abo.PLATZHALTER_ARTIKEL, "price_determination": "Fixed Rate", "cost": 0},
	]
	for plan in plaene:
		if frappe.db.exists("Subscription Plan", plan["plan_name"]):
			continue
		frappe.get_doc(
			{"doctype": "Subscription Plan", "currency": "EUR", "billing_interval": "Month", "billing_interval_count": 1, **plan}
		).insert(ignore_permissions=True)
