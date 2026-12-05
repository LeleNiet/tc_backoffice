"""BO-18: Einrichtung für Termine (Microsoft Graph) und Telefonie (sipgate).

Die Abläufe stehen in tc_backoffice/termine.py und tc_backoffice/telefonie.py.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

DEAL = [
	dict(
		fieldname="tc_ae",
		label="AE für den Termin",
		fieldtype="Link",
		options="User",
		insert_after="tc_termin_art",
	),
	dict(
		fieldname="tc_termin_ort",
		label="Adresse vor Ort",
		fieldtype="Small Text",
		insert_after="tc_ae",
		depends_on="eval:doc.tc_termin_art=='Vor Ort'",
	),
	dict(
		fieldname="tc_teams_link",
		label="Teams-Link",
		fieldtype="Data",
		options="URL",
		read_only=1,
		insert_after="tc_termin_ort",
		depends_on="tc_teams_link",
	),
	dict(
		fieldname="tc_termin_kennung",
		label="Kennung des Termins in Outlook",
		fieldtype="Data",
		read_only=1,
		hidden=1,
		no_copy=1,
		insert_after="tc_teams_link",
	),
]
ANRUF = [
	dict(
		fieldname="tc_ticket",
		label="Ticket",
		fieldtype="Link",
		options="HD Ticket",
		read_only=1,
		no_copy=1,
		insert_after="summary",
	),
]

TERMIN_SKRIPT = """// Termin buchen im Kalender des AE (BO-18). Freie Zeiten aus Outlook, Einladung an den Kunden.
const tc_termin_dialog = (frm) => {
	let d = null;
	function laden() {
		if (!d) return;
		const { tag, dauer } = d.get_values(true);
		if (!tag) return;
		frappe.call({ method: "tc_backoffice.termine.freie_zeiten", args: { deal: frm.doc.name, tag, dauer } }).then((r) => {
			const zeiten = (r.message || []).map((z) => ({ value: z, label: frappe.datetime.str_to_user(z).slice(0, -3) }));
			d.set_df_property("beginn", "options", zeiten);
			d.set_df_property("beginn", "description", zeiten.length ? "" : __("An diesem Tag ist nichts frei."));
		});
	}
	d = new frappe.ui.Dialog({
		title: __("Termin buchen"),
		fields: [
			{ fieldname: "tag", fieldtype: "Date", label: __("Tag"), reqd: 1, default: frappe.datetime.add_days(frappe.datetime.get_today(), 1), onchange: () => laden() },
			{ fieldname: "dauer", fieldtype: "Int", label: __("Dauer (Minuten)"), description: __("Leer: Vorgabe aus den Einstellungen"), onchange: () => laden() },
			{ fieldname: "beginn", fieldtype: "Select", label: __("Freie Zeit"), reqd: 1 },
			{ fieldname: "art", fieldtype: "Select", label: __("Teams oder vor Ort"), options: ["Teams", "Vor Ort"], reqd: 1, default: frm.doc.tc_termin_art || "Teams" },
			{ fieldname: "ort", fieldtype: "Small Text", label: __("Adresse vor Ort"), depends_on: "eval:doc.art=='Vor Ort'", mandatory_depends_on: "eval:doc.art=='Vor Ort'", default: frm.doc.tc_termin_ort },
		],
		primary_action_label: __("Buchen und einladen"),
		primary_action(werte) {
			frappe.call({
				method: "tc_backoffice.termine.termin_buchen",
				args: { deal: frm.doc.name, beginn: werte.beginn, art: werte.art, dauer: werte.dauer, ort: werte.ort },
				freeze: true,
			}).then(() => { d.hide(); frm.reload_doc(); frappe.show_alert({ message: __("Termin gebucht"), indicator: "green" }); });
		},
	});
	d.show();
	laden();
};
frappe.ui.form.on("CRM Deal", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Termin buchen"), () => tc_termin_dialog(frm));
		if (frm.doc.tc_teams_link) frm.add_custom_button(__("Teams öffnen"), () => window.open(frm.doc.tc_teams_link, "_blank", "noopener"));
	},
});
"""

TICKET_SKRIPT = """// Anruf wird mit einem Klick ein Ticket (BO-18).
frappe.ui.form.on("Call Log", {
	refresh(frm) {
		if (frm.is_new()) return;
		if (frm.doc.tc_ticket) {
			frm.add_custom_button(__("Ticket öffnen"), () => frappe.set_route("Form", "HD Ticket", frm.doc.tc_ticket));
			return;
		}
		frm.add_custom_button(__("Ticket anlegen"), () =>
			frappe.call({ method: "tc_backoffice.telefonie.ticket_aus_anruf", args: { call_log: frm.doc.name }, freeze: true })
				.then((r) => { frm.reload_doc(); frappe.show_alert({ message: __("Ticket {0} angelegt", [r.message]), indicator: "green" }); })
		);
	},
});
"""

SKRIPTE = {
	"TC Termin buchen": ("CRM Deal", TERMIN_SKRIPT),
	"TC Ticket aus Anruf": ("Call Log", TICKET_SKRIPT),
}


def einrichten():
	felder = {}
	if frappe.db.exists("DocType", "CRM Deal"):
		felder["CRM Deal"] = DEAL
	if frappe.db.exists("DocType", "HD Ticket"):
		felder["Call Log"] = ANRUF
	create_custom_fields(felder, update=True)
	for name, (doctype, skript) in SKRIPTE.items():
		if frappe.db.exists("DocType", doctype):
			_skript(name, doctype, skript)


def _skript(name: str, doctype: str, skript: str):
	doc = (
		frappe.get_doc("Client Script", name)
		if frappe.db.exists("Client Script", name)
		else frappe.new_doc("Client Script")
	)
	if doc.get("script") == skript and doc.enabled:
		return
	doc.update(
		{
			"name": name,
			"dt": doctype,
			"view": "Form",
			"enabled": 1,
			"script": skript,
			"module": "Traeger Complete",
		}
	)
	if doc.is_new():
		doc.insert(ignore_permissions=True, set_name=name)
	else:
		doc.save(ignore_permissions=True)
