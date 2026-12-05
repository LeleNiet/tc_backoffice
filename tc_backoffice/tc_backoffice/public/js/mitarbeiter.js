// BO-19: Am Mitarbeiter die persönliche Checkliste für Ein- und Austritt öffnen oder anlegen.
// Eine neue Checkliste füllt der Server aus den Vorlagen der Rollen bzw. aus der Eintritts-Checkliste.
frappe.ui.form.on("Employee", {
	refresh(frm) {
		if (frm.is_new() || !frappe.model.can_read("TC Zugangscheckliste")) return;
		const gruppe = __("Checkliste Ein- und Austritt");
		["Eintritt", "Austritt"].forEach((art) => {
			frm.add_custom_button(__(art), () => {
				frappe.db.get_value("TC Zugangscheckliste", { mitarbeiter: frm.doc.name, art: art }, "name").then((r) => {
					const name = r.message && r.message.name;
					if (name) {
						frappe.set_route("Form", "TC Zugangscheckliste", name);
					} else if (frappe.model.can_create("TC Zugangscheckliste")) {
						frappe.db.insert({ doctype: "TC Zugangscheckliste", art: art, mitarbeiter: frm.doc.name }).then((doc) => {
							frappe.set_route("Form", "TC Zugangscheckliste", doc.name);
						});
					}
				});
			}, gruppe);
		});
	},
});
