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
		if (frm.doc.tc_mandant_id) {
			frm.add_custom_button(__("Mandant öffnen"), () => {
				frappe.call("tc_backoffice.produkt.plattform_link", { kunde: frm.doc.name }).then(({ message: url }) => {
					if (url) window.open(url, "_blank", "noopener");
					else frappe.msgprint(__("Adresse der Plattform fehlt in den TC Einstellungen."));
				});
			}, __("Träger Complete"));
		}
		frappe.db.get_value("TC Mandantenstatus", { kunde: frm.doc.name },
			["name", "zustand", "grund", "einrichtung_stand", "paket", "teilnehmende", "standorte_anzahl", "einladung"]
		).then(({ message: m }) => {
			if (!m || !m.name) return;
			const farbe = { aktiv: "green", nur_lesen: "orange", gesperrt: "red", test: "blue" }[m.zustand] || "gray";
			frm.dashboard.add_indicator(__("Produkt: {0}", [__(m.zustand || "-")]) + (m.grund ? ` (${__(m.grund)})` : ""), farbe);
			frm.dashboard.add_indicator(__("Einrichtung: {0}", [__(m.einrichtung_stand || "-")]), m.einrichtung_stand === "abgeschlossen" ? "green" : "orange");
			frm.dashboard.add_indicator(__("Paket: {0}", [m.paket || "-"]), "blue");
			frm.dashboard.add_indicator(__("{0} Teilnehmende, {1} Standorte", [m.teilnehmende || 0, m.standorte_anzahl || 0]), "gray");
			frm.add_custom_button(__("Mandantenstatus"), () => frappe.set_route("Form", "TC Mandantenstatus", m.name), __("Träger Complete"));
			if (m.einladung === "offen" && frappe.user.has_role(["TC Onboarding Support", "TC Geschäftsführung", "TC Technik", "System Manager"])) {
				frm.add_custom_button(__("Einladung neu senden"), () => {
					frappe.prompt([
						{ fieldname: "name", fieldtype: "Data", label: __("Name"), reqd: 1 },
						{ fieldname: "email", fieldtype: "Data", options: "Email", label: __("E-Mail"), reqd: 1 },
					], (w) => frappe.call("tc_backoffice.produkt.einladung_neu_senden", { kunde: frm.doc.name, name: w.name, email: w.email })
						.then(() => frappe.show_alert({ message: __("Einladung geht an die neue Adresse."), indicator: "green" })),
					__("Einladung an korrigierte Adresse"), __("Senden"));
				}, __("Träger Complete"));
			}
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
