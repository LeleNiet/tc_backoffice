// BO-20: Knöpfe „Veröffentlichen“ und „Zurückziehen“, Funktionsschlüssel aus dem Produkt.
frappe.ui.form.on("TC Neuigkeit", {
	onload(frm) {
		frappe.call("tc_backoffice.neuigkeiten.funktionen").then((r) => {
			const liste = (r.message || []).map((f) => ({ value: f.schluessel, label: f.name || f.schluessel }));
			frm.set_df_property("funktion", "options", liste);
		});
	},
	refresh(frm) {
		const inhalt_offen = frm.doc.zustand === "Entwurf";
		["art", "titel", "text", "funktion"].forEach((f) => frm.set_df_property(f, "read_only", inhalt_offen ? 0 : 1));
		if (frm.is_new() || !frm.perm[0]?.write) return;
		const aktion = (methode, label, frage) =>
			frm.add_custom_button(__(label), () =>
				frappe.confirm(__(frage), () =>
					frappe.call({ method: `tc_backoffice.neuigkeiten.${methode}`, args: { name: frm.doc.name }, freeze: true }).then(() => {
						frappe.show_alert({ message: __("An das Produkt übergeben"), indicator: "green" });
						frm.reload_doc();
					})
				)
			);
		if (["Entwurf", "Zurückgezogen"].includes(frm.doc.zustand) && !frm.is_dirty()) {
			aktion("veroeffentlichen", "Veröffentlichen", "Eintrag für alle Träger veröffentlichen?");
		}
		if (frm.doc.zustand === "Veröffentlicht") {
			aktion("zurueckziehen", "Zurückziehen", "Eintrag bei allen Trägern zurückziehen?");
		}
	},
});
