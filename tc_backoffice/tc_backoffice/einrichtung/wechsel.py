"""BO-10: Paketstände am Abo, Knöpfe für Paketwunsch und Nur-Lese-Zugang."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

ABO = [
	dict(
		fieldname="tc_paketstaende",
		label="Paketstände aus dem Produkt",
		fieldtype="Table",
		options="TC Abo Paketstand",
		read_only=1,
		no_copy=1,
		insert_after="tc_paket",
	),
]

ABO_SKRIPT = """// Paketwunsch ans Produkt (BO-10). Die Wechselregel entscheidet das Produkt.
frappe.ui.form.on("Subscription", {
	refresh(frm) {
		if (frm.is_new() || frm.doc.party_type !== "Customer") return;
		if (!frappe.user.has_role(["TC Onboarding Support", "TC Geschäftsführung", "System Manager"])) return;
		frm.add_custom_button(__("Paketwunsch"), () => {
			frappe.prompt([
				{ fieldname: "paket", label: __("Paket"), fieldtype: "Select", options: "Basic\\nPremium\\nUltra", reqd: 1 },
				{ fieldname: "eingang", label: __("Wunsch eingegangen am"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
			], (w) => frappe.call("tc_backoffice.wechsel.paket_wuenschen", { abo: frm.doc.name, paket: w.paket, eingang: w.eingang })
				.then(() => frappe.show_alert({ message: __("Wunsch an das Produkt übergeben"), indicator: "green" })),
			__("Paketwunsch"), __("Übergeben"));
		}, __("Träger Complete"));
	},
});
"""

KUNDE_SKRIPT = """// Nur-Lese-Zugang im Produkt (BO-10): nur mit Freigabe eines Gründers
frappe.ui.form.on("Customer", {
	refresh(frm) {
		if (frm.is_new() || !frappe.user.has_role("TC Geschäftsführung")) return;
		const dialog = (methode, titel) => frappe.prompt([
			{ fieldname: "grund", label: __("Grund"), fieldtype: "Select", options: "zahlungsverzug\\nvertragsende", reqd: 1 },
			{ fieldname: "anlass", label: __("Anlass"), fieldtype: "Small Text" },
		], (w) => frappe.call(methode, { kunde: frm.doc.name, grund: w.grund, anlass: w.anlass })
			.then(() => frappe.show_alert({ message: __("An das Produkt übergeben"), indicator: "green" })), titel, __("Übergeben"));
		frm.add_custom_button(__("Nur lesen setzen"), () => dialog("tc_backoffice.wechsel.einschraenkung_setzen", __("Nur lesen setzen")), __("Träger Complete"));
		frm.add_custom_button(__("Nur lesen aufheben"), () => dialog("tc_backoffice.wechsel.einschraenkung_aufheben", __("Nur lesen aufheben")), __("Träger Complete"));
	},
});
"""

SKRIPTE = {
	"TC Paketwunsch am Abo": ("Subscription", ABO_SKRIPT),
	"TC Einschränkung am Kunden": ("Customer", KUNDE_SKRIPT),
}


def einrichten():
	create_custom_fields({"Subscription": ABO}, update=True)
	for name, (dt, skript) in SKRIPTE.items():
		doc = frappe.get_doc("Client Script", name) if frappe.db.exists("Client Script", name) else frappe.new_doc("Client Script")
		if doc.get("script") == skript and doc.enabled:
			continue
		doc.update({"dt": dt, "view": "Form", "enabled": 1, "script": skript, "module": "Traeger Complete"})
		if doc.is_new():
			doc.insert(ignore_permissions=True, set_name=name)
		else:
			doc.save(ignore_permissions=True)
