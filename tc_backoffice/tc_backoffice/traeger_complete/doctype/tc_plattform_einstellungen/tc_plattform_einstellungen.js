// Plattform-Einstellungen: Stand beim Öffnen aus dem Produkt, Abschnitte wie auf der Seite „Pakete“ der Plattform.
frappe.ui.form.on("TC Plattform Einstellungen", {
	onload(frm) {
		frappe.call({ method: "tc_backoffice.plattform.abholen", args: { was: "einstellungen" } }).then((r) => {
			if (r.message && !frm.is_dirty()) frm.reload_doc();
		});
	},
	refresh(frm) {
		const farbe = { "Im Produkt": "green", "Wird übergeben": "orange", Fehler: "red" }[frm.doc.uebergabe];
		if (farbe) frm.dashboard.set_headline_alert(__(frm.doc.uebergabe) + (frm.doc.letzter_fehler ? `: ${frappe.utils.escape_html(frm.doc.letzter_fehler)}` : ""), farbe);
		frm.add_custom_button(__("Aus dem Produkt laden"), () =>
			frappe.call({ method: "tc_backoffice.plattform.abholen", args: { was: "einstellungen" }, freeze: true }).then(() => frm.reload_doc())
		);
		if (frm.perm[0] && frm.perm[0].write) {
			frm.add_custom_button(__("Domain sperren"), () => {
				const d = new frappe.ui.Dialog({
					title: __("Domain sperren"),
					fields: [{ fieldname: "domain", fieldtype: "Data", label: __("Domain"), reqd: 1, description: __("Ohne „@“, zum Beispiel „beispiel.de“.") }],
					primary_action_label: __("Sperren"),
					primary_action(werte) {
						d.hide();
						frm.add_child("domains", { domain: werte.domain });
						frm.save();
					},
				});
				d.show();
			});
		}
	},
});
