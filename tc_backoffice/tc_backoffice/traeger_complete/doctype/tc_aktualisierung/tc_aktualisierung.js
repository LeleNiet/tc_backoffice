// BO-20: Knöpfe „Eintragen“ und „Absagen“.
frappe.ui.form.on("TC Aktualisierung", {
	refresh(frm) {
		const entwurf = frm.doc.zustand === "Entwurf";
		["beginn", "ende", "vorlauf_stunden", "hinweis"].forEach((f) => frm.set_df_property(f, "read_only", entwurf ? 0 : 1));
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
		if (entwurf && !frm.is_dirty()) {
			aktion("eintragen", "Eintragen", "Zeitfenster allen Trägern ankündigen? Ein schon eingetragenes wird ersetzt.");
		}
		if (frm.doc.zustand === "Eingetragen") {
			aktion("absagen", "Absagen", "Geplante Aktualisierung absagen?");
		}
	},
});
