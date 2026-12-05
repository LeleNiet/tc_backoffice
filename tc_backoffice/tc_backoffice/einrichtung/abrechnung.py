"""BO-11: Felder für die Verbrauchszeilen und kaufmännische Rundung."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

FELDER = {
	"Sales Invoice": [
		dict(
			fieldname="tc_nutzungsmeldung",
			label="Nutzungsmeldung",
			fieldtype="Link",
			options="TC Nutzungsmeldung",
			read_only=1,
			no_copy=1,
			insert_after="subscription",
		),
	],
	"Sales Invoice Item": [
		dict(fieldname="tc_standort_id", label="Standort-ID", fieldtype="Data", read_only=1, no_copy=1, insert_after="description"),
		dict(fieldname="tc_leistungsmonat", label="Leistungsmonat", fieldtype="Data", read_only=1, no_copy=1, insert_after="tc_standort_id"),
		dict(
			fieldname="tc_ursprungsrechnung",
			label="Ursprüngliche Rechnung",
			fieldtype="Link",
			options="Sales Invoice",
			read_only=1,
			no_copy=1,
			insert_after="tc_leistungsmonat",
		),
	],
	"Subscription": [
		dict(
			fieldname="tc_standort_ids",
			label="Standorte mit eigener Rechnung",
			fieldtype="Small Text",
			depends_on="eval:doc.tc_abo_art=='Neben-Abo'",
			description="Standort-IDs aus dem Produkt, je Zeile eine. Ihre UE stehen auf der Rechnung dieses Abos.",
			insert_after="tc_haupt_abo",
		),
	],
}

# Geld wird kaufmännisch gerundet (0,005 → 0,01), wie in den Tests der eigenen App
RUNDUNG = "Commercial Rounding"


def einrichten():
	create_custom_fields(FELDER, update=True)
	if frappe.db.get_single_value("System Settings", "rounding_method") != RUNDUNG:
		frappe.db.set_single_value("System Settings", "rounding_method", RUNDUNG)
		frappe.clear_cache()
