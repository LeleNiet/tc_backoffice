// Pakete: Stand beim Öffnen aus dem Produkt; Haken wie in der Plattform (kleineres Paket im größeren).
const TC_STUFEN = ["basic", "premium", "ultra"];

frappe.ui.form.on("TC Pakete", {
	onload(frm) {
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
		frm.add_custom_button(__("Preisänderungen"), () => frappe.set_route("List", "TC Preisaenderung"));
		// Spaltenköpfe der Tabelle mit den Namen der Pakete
		const grid = frm.fields_dict.funktionen.grid;
		TC_STUFEN.forEach((p) => grid.update_docfield_property(p, "label", frm.doc[`${p}_name`] || p));
	},
});

frappe.ui.form.on("TC Paket Funktion", {
	basic(frm, cdt, cdn) { tc_haken_folgen(frm, cdt, cdn, "basic"); },
	premium(frm, cdt, cdn) { tc_haken_folgen(frm, cdt, cdn, "premium"); },
	ultra(frm, cdt, cdn) { tc_haken_folgen(frm, cdt, cdn, "ultra"); },
});

function tc_haken_folgen(frm, cdt, cdn, stufe) {
	const zeile = locals[cdt][cdn];
	const i = TC_STUFEN.indexOf(stufe);
	// An: auch in allen größeren Paketen. Aus: auch in allen kleineren.
	const betroffen = zeile[stufe] ? TC_STUFEN.slice(i + 1) : TC_STUFEN.slice(0, i);
	betroffen.forEach((p) => { if (zeile[p] !== zeile[stufe]) frappe.model.set_value(cdt, cdn, p, zeile[stufe]); });
}
