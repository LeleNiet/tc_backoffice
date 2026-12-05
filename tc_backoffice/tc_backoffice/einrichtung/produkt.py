"""BO-08: Felder am Kunden für die Verbindung zum Produkt."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

KUNDE = [
	dict(fieldname="tc_produkt_abschnitt", label="Träger Complete", fieldtype="Tab Break", insert_after="companies"),
	dict(fieldname="tc_kurzname", label="Kurzname im Produkt", fieldtype="Data", insert_after="tc_produkt_abschnitt"),
	dict(fieldname="tc_mandant_id", label="Mandanten-ID", fieldtype="Data", read_only=1, no_copy=1, insert_after="tc_kurzname"),
	dict(fieldname="tc_crm_deal", label="Deal", fieldtype="Link", options="CRM Deal", read_only=1, no_copy=1, insert_after="tc_mandant_id"),
	dict(fieldname="tc_spalte_1", fieldtype="Column Break", insert_after="tc_crm_deal"),
	dict(fieldname="tc_rechnungsempfaenger", label="Rechnungsempfänger", fieldtype="Select", options="\nZentral\nJe Standort", insert_after="tc_spalte_1"),
	dict(fieldname="tc_zahlungsweg", label="Zahlungsweg", fieldtype="Select", options="\nÜberweisung\nLastschrift", insert_after="tc_rechnungsempfaenger"),
]


def einrichten():
	create_custom_fields({"Customer": KUNDE}, update=True)
	kunde_skript()


KUNDE_SKRIPT = """// Stand des Mandanten im Produkt oben im Kundenformular (BO-09)
frappe.ui.form.on("Customer", {
	refresh(frm) {
		if (frm.is_new()) return;
		frappe.db.get_value("TC Mandantenstatus", { kunde: frm.doc.name },
			["name", "zustand", "grund", "einrichtung_stand", "paket", "teilnehmende", "standorte_anzahl"]
		).then(({ message: m }) => {
			if (!m || !m.name) return;
			const farbe = { aktiv: "green", nur_lesen: "orange", gesperrt: "red", test: "blue" }[m.zustand] || "gray";
			frm.dashboard.add_indicator(__("Produkt: {0}", [__(m.zustand || "-")]) + (m.grund ? ` (${__(m.grund)})` : ""), farbe);
			frm.dashboard.add_indicator(__("Einrichtung: {0}", [__(m.einrichtung_stand || "-")]), m.einrichtung_stand === "abgeschlossen" ? "green" : "orange");
			frm.dashboard.add_indicator(__("Paket: {0}", [m.paket || "-"]), "blue");
			frm.dashboard.add_indicator(__("{0} Teilnehmende, {1} Standorte", [m.teilnehmende || 0, m.standorte_anzahl || 0]), "gray");
			frm.add_custom_button(__("Mandantenstatus"), () => frappe.set_route("Form", "TC Mandantenstatus", m.name), __("Träger Complete"));
		});
	},
});
"""


def kunde_skript():
	name = "TC Mandantenstatus am Kunden"
	doc = frappe.get_doc("Client Script", name) if frappe.db.exists("Client Script", name) else frappe.new_doc("Client Script")
	if doc.get("script") == KUNDE_SKRIPT and doc.enabled:
		return
	doc.update({"dt": "Customer", "view": "Form", "enabled": 1, "script": KUNDE_SKRIPT, "module": "Traeger Complete"})
	if doc.is_new():
		doc.insert(ignore_permissions=True, set_name=name)
	else:
		doc.save(ignore_permissions=True)
