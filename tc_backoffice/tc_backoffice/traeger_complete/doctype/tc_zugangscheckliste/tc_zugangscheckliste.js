// Checkliste Ein- und Austritt: Vorlagen aus den Rollen vorbelegen, Punkte übernehmen.
frappe.ui.form.on("TC Zugangscheckliste", {
	refresh(frm) {
		if (frm.is_new()) {
			if (frm.doc.mitarbeiter && !(frm.doc.vorlagenwahl || []).length) frm.trigger("mitarbeiter");
			frm.set_intro(__("Mitarbeiter und Art wählen, Vorlagen prüfen und speichern: Die Punkte werden aus den Vorlagen übernommen, beim Austritt aus der Eintritts-Checkliste der Person."), "blue");
			return;
		}
		frm.set_intro("");
		if (frm.perm[0] && frm.perm[0].write) {
			frm.add_custom_button(__("Punkte aus Vorlagen übernehmen"), () => {
				frm.call("punkte_uebernehmen").then((r) => {
					frappe.show_alert({ message: __("{0} Punkte übernommen", [r.message || 0]), indicator: "green" });
					frm.reload_doc();
				});
			});
		}
	},
	mitarbeiter(frm) {
		if (!frm.is_new() || !frm.doc.mitarbeiter) return;
		frappe.call("tc_backoffice.team.vorlagen_vorschlag", { mitarbeiter: frm.doc.mitarbeiter }).then((r) => {
			frm.clear_table("vorlagenwahl");
			(r.message || []).forEach((v) => frm.add_child("vorlagenwahl", { vorlage: v }));
			frm.refresh_field("vorlagenwahl");
		});
	},
});
