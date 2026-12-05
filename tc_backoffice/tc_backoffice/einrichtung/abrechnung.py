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
		# BO-24: Zeitpunkt der Ablage im Produkt
		dict(
			fieldname="tc_im_produkt_am",
			label="Im Produkt abgelegt am",
			fieldtype="Datetime",
			read_only=1,
			no_copy=1,
			allow_on_submit=1,
			insert_after="tc_nutzungsmeldung",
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


LAUF_SKRIPT = """// Freigabe einer Ausnahme im Monatslauf (BO-12): nur Geschäftsführung
frappe.ui.form.on("TC Rechnungslauf", {
	refresh(frm) {
		if (!["Ausnahme", "Wartet auf Freigabe"].includes(frm.doc.schritt) || !frappe.user.has_role("TC Geschäftsführung")) return;
		frm.add_custom_button(__("Freigeben, buchen und verschicken"), () =>
			frappe.confirm(__("Rechnung {0} buchen und verschicken?", [frm.doc.rechnung]), () =>
				frappe.call("tc_backoffice.rechnungslauf.freigeben", { lauf: frm.doc.name }).then(() => frm.reload_doc())));
	},
});
"""


def einrichten():
	create_custom_fields(FELDER, update=True)
	_skript("TC Freigabe Rechnungslauf", "TC Rechnungslauf", LAUF_SKRIPT)
	if frappe.db.get_single_value("System Settings", "rounding_method") != RUNDUNG:
		frappe.db.set_single_value("System Settings", "rounding_method", RUNDUNG)
		frappe.clear_cache()


def _skript(name: str, dt: str, skript: str):
	doc = frappe.get_doc("Client Script", name) if frappe.db.exists("Client Script", name) else frappe.new_doc("Client Script")
	if doc.get("script") == skript and doc.enabled:
		return
	doc.update({"dt": dt, "view": "Form", "enabled": 1, "script": skript, "module": "Traeger Complete"})
	if doc.is_new():
		doc.insert(ignore_permissions=True, set_name=name)
	else:
		doc.save(ignore_permissions=True)
