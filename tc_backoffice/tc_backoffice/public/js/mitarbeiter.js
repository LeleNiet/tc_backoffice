// BO-19: Am Mitarbeiter die persönliche Checkliste für Ein- und Austritt öffnen oder erstellen und
// zeigen, was die Person beim Eintritt bekommen hat und ob es beim Austritt entzogen ist.
frappe.ui.form.on("Employee", {
	refresh(frm) {
		if (frm.is_new() || !frappe.model.can_read("TC Zugangscheckliste")) return;
		const gruppe = __("Checkliste Ein- und Austritt");
		[["Eintritt", __("Eintritts-Checkliste")], ["Austritt", __("Austritts-Checkliste erstellen")]].forEach(([art, titel]) => {
			frm.add_custom_button(titel, () => {
				frappe.db.get_value("TC Zugangscheckliste", { mitarbeiter: frm.doc.name, art: art }, "name").then((r) => {
					const name = r.message && r.message.name;
					if (name) {
						frappe.set_route("Form", "TC Zugangscheckliste", name);
					} else {
						frappe.new_doc("TC Zugangscheckliste", { art: art, mitarbeiter: frm.doc.name });
					}
				});
			}, gruppe);
		});
		const feld = frm.get_field("tc_erhalten_html");
		if (!feld) return;
		frappe.call("tc_backoffice.team.erhalten", { mitarbeiter: frm.doc.name }).then((r) => {
			const zeilen = r.message || [];
			const e = frappe.utils.escape_html;
			const kopf = `<p class="text-muted">${__("Beim Eintritt abgehakte Punkte und was beim Austritt rückgängig zu machen ist. Pflege über „Checkliste Ein- und Austritt“ oben.")}</p>`;
			if (!zeilen.length) {
				feld.$wrapper.html(kopf + `<p>${__("Noch nichts abgehakt.")}</p>`);
				return;
			}
			feld.$wrapper.html(kopf + `<table class="table table-bordered table-sm">
				<thead><tr><th>${__("Bereich")}</th><th>${__("Erhalten")}</th><th>${__("Am")}</th><th>${__("Beim Austritt")}</th><th>${__("Stand")}</th></tr></thead>
				<tbody>${zeilen.map((z) => `<tr><td>${e(z.bereich || "")}</td><td>${e(z.aufgabe)}</td><td>${z.erhalten_am ? frappe.datetime.str_to_user(z.erhalten_am).split(" ")[0] : ""}</td>
					<td>${e(z.rueckgabe)}</td><td>${z.entzogen ? __("entzogen") : __("noch vorhanden")}</td></tr>`).join("")}</tbody></table>`);
		});
	},
});
