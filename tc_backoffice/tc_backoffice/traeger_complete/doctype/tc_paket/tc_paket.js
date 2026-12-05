// Pakete: Stand beim Öffnen aus dem Produkt, Liste der Zusatzfunktionen kommt nur vom Produkt.
frappe.ui.form.on("TC Paket", {
	onload(frm) {
		if (frm.is_dirty()) return;
		frappe.call({ method: "tc_backoffice.plattform.abholen", args: { was: "pakete" } }).then((r) => {
			if (r.message && !frm.is_dirty()) frm.reload_doc();
		});
	},
	refresh(frm) {
		frm.set_df_property("funktionen", "cannot_add_rows", 1);
		frm.set_df_property("funktionen", "cannot_delete_rows", 1);
		const farbe = { "Im Produkt": "green", "Wird übergeben": "orange", Fehler: "red" }[frm.doc.uebergabe];
		if (farbe) frm.dashboard.set_headline_alert(__(frm.doc.uebergabe) + (frm.doc.letzter_fehler ? `: ${frappe.utils.escape_html(frm.doc.letzter_fehler)}` : ""), farbe);
		frm.add_custom_button(__("Aus dem Produkt laden"), () =>
			frappe.call({ method: "tc_backoffice.plattform.abholen", args: { was: "pakete" }, freeze: true }).then(() => frm.reload_doc())
		);
		if (frm.doc.artikel) {
			frm.add_custom_button(__("Preis ändern"), () =>
				frappe.new_doc("TC Preisaenderung", { artikel: frm.doc.artikel, preis_alt: frm.doc.preis_je_ue })
			);
		}
	},
});
