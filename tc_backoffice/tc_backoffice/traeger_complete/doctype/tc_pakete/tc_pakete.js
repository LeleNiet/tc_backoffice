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
		frm.set_df_property("grund", "cannot_add_rows", 1);
		frm.set_df_property("grund", "cannot_delete_rows", 1);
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
	fest(frm, cdt, cdn) { if (locals[cdt][cdn].fest) tc_verschieben(frm, cdt, cdn, "grund"); },
});

frappe.ui.form.on("TC Grundfunktion", {
	fest(frm, cdt, cdn) { if (!locals[cdt][cdn].fest) tc_verschieben(frm, cdt, cdn, "funktionen"); },
});

// Bereiche wie auf der Seite „Pakete“ der Plattform
const TC_BEREICHE = { personal: "Personal", teilnehmende: "Teilnehmende", vertrieb: "Vertrieb und Vermittlung", anbindung: "Website und Anbindungen", ki: "KI" };

function tc_verschieben(frm, cdt, cdn, ziel) {
	// Haken „Grundfunktion“: Zeile wechselt die Tabelle. Neue Zusatzfunktion zunächst nur in Ultra; die Reihenfolge ordnet das Speichern.
	const zeile = locals[cdt][cdn];
	const werte = { bezeichnung: zeile.bezeichnung, funktion: zeile.funktion, bereich_zusatz: zeile.bereich_zusatz };
	if (ziel === "grund") frm.add_child("grund", { ...werte, fest: 1 });
	else frm.add_child("funktionen", { ...werte, fest: 0, gruppe: TC_BEREICHE[zeile.bereich_zusatz] || __("Weitere Funktionen"), basic: 0, premium: 0, ultra: 1 });
	const quelle = ziel === "grund" ? "funktionen" : "grund";
	frm.doc[quelle] = frm.doc[quelle].filter((z) => z.name !== cdn);
	frm.doc[quelle].forEach((z, i) => { z.idx = i + 1; });
	frm.refresh_field("grund");
	frm.refresh_field("funktionen");
	frm.dirty();
	frappe.show_alert({
		message: ziel === "grund" ? __("{0} ist jetzt Grundfunktion.", [werte.bezeichnung]) : __("{0} ist jetzt Zusatzfunktion, zunächst nur in Ultra.", [werte.bezeichnung]),
		indicator: "blue",
	});
}

function tc_haken_folgen(frm, cdt, cdn, stufe) {
	const zeile = locals[cdt][cdn];
	const i = TC_STUFEN.indexOf(stufe);
	// An: auch in allen größeren Paketen. Aus: auch in allen kleineren.
	const betroffen = zeile[stufe] ? TC_STUFEN.slice(i + 1) : TC_STUFEN.slice(0, i);
	betroffen.forEach((p) => { if (zeile[p] !== zeile[stufe]) frappe.model.set_value(cdt, cdn, p, zeile[stufe]); });
}
