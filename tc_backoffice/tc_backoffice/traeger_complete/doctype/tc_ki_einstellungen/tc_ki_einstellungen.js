// Smart für alle Träger: Stand beim Öffnen aus dem Produkt, Modelle nur aus der Liste des Produkts.
frappe.ui.form.on("TC KI Einstellungen", {
	onload(frm) {
		frappe.call({ method: "tc_backoffice.plattform.abholen", args: { was: "ki" } }).then((r) => {
			if (r.message && !frm.is_dirty()) frm.reload_doc();
		});
	},
	refresh(frm) {
		const modelle = JSON.parse(frm.doc.modelle || "[]").map((m) => ({ value: m.modell, label: m.name || m.modell }));
		frm.set_df_property("modell", "options", modelle);
		const farbe = { "Im Produkt": "green", "Wird übergeben": "orange", Fehler: "red" }[frm.doc.uebergabe];
		if (farbe) frm.dashboard.set_headline_alert(__(frm.doc.uebergabe) + (frm.doc.letzter_fehler ? `: ${frappe.utils.escape_html(frm.doc.letzter_fehler)}` : ""), farbe);
		frm.add_custom_button(__("Aus dem Produkt laden"), () =>
			frappe.call({ method: "tc_backoffice.plattform.abholen", args: { was: "ki" }, freeze: true }).then(() => frm.reload_doc())
		);
		frm.add_custom_button(__("Anweisungen"), () => frappe.set_route("List", "TC KI Anweisung"));
	},
});
