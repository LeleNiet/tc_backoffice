// BO-15: Anruf vermerken, freigeben oder ablehnen. Die Prüfung der Rechte liegt auf dem Server.
frappe.ui.form.on("TC Einschraenkungsvorschlag", {
	refresh(frm) {
		if (frm.doc.status !== "Offen") return;
		const aufruf = (methode, felder, titel, knopf) => frappe.prompt(felder, (w) =>
			frappe.call(`tc_backoffice.mahnung.${methode}`, { vorschlag: frm.doc.name, ...w }).then(() => frm.reload_doc()),
			titel, knopf);
		if (frappe.user.has_role(["TC Onboarding Support", "TC Buchhaltung", "TC Geschäftsführung"])) {
			frm.add_custom_button(__("Anruf vermerken"), () => aufruf("anruf_vermerken",
				[{ fieldname: "notiz", label: __("Notiz zum Anruf"), fieldtype: "Small Text", reqd: 1 }],
				__("Anruf und Ankündigung"), __("Vermerken")));
		}
		if (frappe.user.has_role("TC Geschäftsführung")) {
			frm.add_custom_button(__("Nur lesen freigeben"), () => aufruf("freigeben",
				[{ fieldname: "begruendung", label: __("Begründung"), fieldtype: "Small Text" }],
				__("Nur lesen freigeben"), __("Freigeben")), __("Entscheidung"));
			frm.add_custom_button(__("Ablehnen"), () => aufruf("ablehnen",
				[{ fieldname: "begruendung", label: __("Begründung"), fieldtype: "Small Text", reqd: 1 }],
				__("Vorschlag ablehnen"), __("Ablehnen")), __("Entscheidung"));
		}
	},
});
