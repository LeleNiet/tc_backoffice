"""BO-16: Knöpfe für die Lastschrift am Kunden und am Mandat (Client Scripts).

Die Abläufe stehen in tc_backoffice/lastschrift.py, die Mandatsseite in www/lastschrift.py.
"""

import frappe

SKRIPTE = {
	"TC Lastschrift am Kunden": (
		"Customer",
		"""// SEPA-Lastschrift über Revolut (BO-16): Link zum Mandat schicken, Mandate und Einzüge ansehen.
frappe.ui.form.on("Customer", {
	refresh(frm) {
		if (frm.is_new()) return;
		const gruppe = __("Lastschrift");
		frm.add_custom_button(__("Link zum Mandat senden"), () => {
			frappe.prompt(
				{ fieldname: "email", fieldtype: "Data", options: "Email", label: __("E-Mail"), default: frm.doc.email_id, reqd: 1 },
				(w) => frappe.call({
					method: "tc_backoffice.lastschrift.mandat_link_senden",
					args: { kunde: frm.doc.name, email: w.email },
					type: "POST",
				}).then((r) => frappe.show_alert({ message: __("Link verschickt ({0})", [r.message]), indicator: "green" })),
				__("Link zum Lastschriftmandat"),
				__("Senden")
			);
		}, gruppe);
		frm.add_custom_button(__("Mandate"), () => frappe.set_route("List", "TC Lastschriftmandat", { kunde: frm.doc.name }), gruppe);
		frm.add_custom_button(__("Einzüge"), () => frappe.set_route("List", "TC Lastschrift", { kunde: frm.doc.name }), gruppe);
	},
});
""",
	),
	"TC Lastschriftmandat Widerruf": (
		"TC Lastschriftmandat",
		"""// Widerruf durch den Kunden (BO-16): ab dann Überweisung, das Mandat bleibt im Verzeichnis.
frappe.ui.form.on("TC Lastschriftmandat", {
	refresh(frm) {
		if (!["Erteilt", "Aktiv"].includes(frm.doc.status)) return;
		frm.add_custom_button(__("Widerrufen"), () => {
			frappe.prompt(
				{ fieldname: "grund", fieldtype: "Small Text", label: __("Grund"), reqd: 1 },
				(w) => frappe.call({
					method: "tc_backoffice.lastschrift.mandat_widerrufen",
					args: { mandat: frm.doc.name, grund: w.grund },
					type: "POST",
				}).then(() => frm.reload_doc()),
				__("Mandat widerrufen"),
				__("Widerrufen")
			);
		});
		frm.add_custom_button(__("Einzüge"), () => frappe.set_route("List", "TC Lastschrift", { mandat: frm.doc.name }));
	},
});
""",
	),
}


def einrichten():
	for name, (doctype, skript) in SKRIPTE.items():
		doc = frappe.get_doc("Client Script", name) if frappe.db.exists("Client Script", name) else frappe.new_doc("Client Script")
		if doc.get("script") == skript and doc.enabled:
			continue
		doc.update({"dt": doctype, "view": "Form", "enabled": 1, "script": skript, "module": "Traeger Complete"})
		if doc.is_new():
			doc.insert(ignore_permissions=True, set_name=name)
		else:
			doc.save(ignore_permissions=True)
