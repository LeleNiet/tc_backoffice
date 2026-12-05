"""BO-23: Knöpfe zum Übernehmen der Bestandsträger am Mandantenstatus (Formular und Liste)."""

import frappe

FORMULAR = """frappe.ui.form.on("TC Mandantenstatus", {
	refresh(frm) {
		if (frm.doc.kunde || !frappe.user.has_role(["TC Geschäftsführung", "System Manager"])) return;
		frm.add_custom_button(__("Als Kunde übernehmen"), () => {
			frappe.prompt([
				{ fieldname: "laufzeit", label: __("Laufzeit"), fieldtype: "Select", options: "Monat\\nJahr", default: "Monat", reqd: 1 },
				{ fieldname: "vertragsbeginn", label: __("Vertragsbeginn"), fieldtype: "Date",
				  description: __("Leer: nächster Monatserster") },
			], (w) => frappe.call("tc_backoffice.bestand.uebernehmen", { kundennummer: frm.doc.kundennummer, ...w })
				.then((r) => { frm.reload_doc(); if (r.message) frappe.set_route("Form", "Customer", r.message.kunde); }),
			__("Als Kunde übernehmen"), __("Übernehmen"));
		}, __("Träger Complete"));
	},
});
"""

LISTE = """frappe.listview_settings["TC Mandantenstatus"] = Object.assign(frappe.listview_settings["TC Mandantenstatus"] || {}, {
	onload(liste) {
		if (!frappe.user.has_role(["TC Geschäftsführung", "System Manager"])) return;
		liste.page.add_inner_button(__("Bestandsträger übernehmen"), () => {
			frappe.prompt([
				{ fieldname: "laufzeit", label: __("Laufzeit"), fieldtype: "Select", options: "Monat\\nJahr", default: "Monat", reqd: 1 },
				{ fieldname: "vertragsbeginn", label: __("Vertragsbeginn"), fieldtype: "Date",
				  description: __("Leer: nächster Monatserster") },
			], (w) => frappe.call("tc_backoffice.bestand.alle_uebernehmen", w).then((r) => {
				const e = r.message;
				const offen = e.offen.map((z) => `${z.kundennummer}: ${z.grund}`)
					.concat(e.fehler.map((z) => `${z.kundennummer}: ${z.fehler}`));
				frappe.msgprint({
					title: __("Bestandsträger"),
					message: __("{0} übernommen.", [e.uebernommen.length]) + (offen.length ? "<br><br>" + __("Offen:") + "<br>" + offen.map(frappe.utils.escape_html).join("<br>") : ""),
				});
				liste.refresh();
			}), __("Alle offenen Mandanten übernehmen"), __("Übernehmen"));
		});
	},
});
"""

SKRIPTE = {
	"TC Bestandsträger am Mandantenstatus": ("Form", FORMULAR),
	"TC Bestandsträger in der Liste": ("List", LISTE),
}


def einrichten():
	for name, (ansicht, skript) in SKRIPTE.items():
		doc = frappe.get_doc("Client Script", name) if frappe.db.exists("Client Script", name) else frappe.new_doc("Client Script")
		if doc.get("script") == skript and doc.enabled and doc.get("view") == ansicht:
			continue
		doc.update({"dt": "TC Mandantenstatus", "view": ansicht, "enabled": 1, "script": skript, "module": "Traeger Complete"})
		if doc.is_new():
			doc.insert(ignore_permissions=True, set_name=name)
		else:
			doc.save(ignore_permissions=True)
