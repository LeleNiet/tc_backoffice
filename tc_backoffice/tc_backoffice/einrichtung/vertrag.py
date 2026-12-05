"""BO-14: Felder am Kunden für den unterschriebenen Vertrag und Knopf im Deal.

Die Abläufe selbst stehen in tc_backoffice/vertrag.py. Die Vorlagen des Vertragspakets
(„TC Vertragsvorlage“) legt die Geschäftsführung an, sobald die Fassungen des Anwalts in
Documenso liegen; es gibt bewusst keine Beispielvorlage.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

KUNDE = [
	dict(
		fieldname="tc_vertrag",
		label="Unterschriebener Vertrag",
		fieldtype="Link",
		options="TC Vertrag",
		read_only=1,
		no_copy=1,
		insert_after="tc_zahlungsweg",
	),
	dict(
		fieldname="tc_vertrag_fassungen",
		label="Unterschriebene Fassungen",
		fieldtype="Data",
		read_only=1,
		no_copy=1,
		insert_after="tc_vertrag",
	),
]

SKRIPT_NAME = "TC Vertrag Deal"
SKRIPT = """// Vertrag zur Unterschrift (BO-14). Den Status „Gewonnen“ setzt danach Documenso über das System.
frappe.ui.form.on("CRM Deal", {
	refresh(frm) {
		if (frm.is_new() || frm.doc.status !== "Vertrag") return;
		frm.add_custom_button(__("Vertrag zur Unterschrift senden"), () => {
			frappe.confirm(__("Vertragspaket an {0} schicken?", [frm.doc.tc_unterzeichner_email]), () =>
				frappe.call("tc_backoffice.vertrag.vertrag_senden", { deal: frm.doc.name }).then((r) => {
					frappe.show_alert({ message: __("Vertrag {0} versendet", [r.message]), indicator: "green" });
					frm.reload_doc();
				})
			);
		});
		frm.add_custom_button(__("Verträge"), () => frappe.set_route("List", "TC Vertrag", { deal: frm.doc.name }));
	},
});
"""


def einrichten():
	create_custom_fields({"Customer": KUNDE}, update=True)
	_skript()


def _skript():
	doc = (
		frappe.get_doc("Client Script", SKRIPT_NAME)
		if frappe.db.exists("Client Script", SKRIPT_NAME)
		else frappe.new_doc("Client Script")
	)
	if doc.get("script") == SKRIPT and doc.enabled:
		return
	doc.update(
		{
			"name": SKRIPT_NAME,
			"dt": "CRM Deal",
			"view": "Form",
			"enabled": 1,
			"script": SKRIPT,
			"module": "Traeger Complete",
		}
	)
	if doc.is_new():
		doc.insert(ignore_permissions=True, set_name=SKRIPT_NAME)
	else:
		doc.save(ignore_permissions=True)
