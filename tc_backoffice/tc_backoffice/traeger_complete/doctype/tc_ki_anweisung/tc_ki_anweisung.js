// Anweisungen an Smart: Entwurf aus der geltenden Fassung, veröffentlichen nur mit Prüfstand, Rückfall auf eine frühere Fassung.
frappe.ui.form.on("TC KI Anweisung", {
	refresh(frm) {
		const entwurf = ["Entwurf", "Fehler"].includes(frm.doc.zustand);
		["text", "notiz", "pruefstand"].forEach((f) => frm.set_df_property(f, "read_only", entwurf ? 0 : 1));
		if (frm.doc.letzter_fehler) frm.dashboard.set_headline_alert(frappe.utils.escape_html(frm.doc.letzter_fehler), "red");
		if (frm.is_new() || !frm.perm[0]?.write) return;
		const aufruf = (methode, frage) =>
			frappe.confirm(__(frage), () =>
				frappe.call({ method: `tc_backoffice.plattform.${methode}`, args: { name: frm.doc.name }, freeze: true }).then(() => {
					frappe.show_alert({ message: __("An das Produkt übergeben"), indicator: "green" });
					frm.reload_doc();
				})
			);
		if (entwurf && !frm.is_dirty() && frm.doc.pruefstand) {
			// Wie in der Plattform: Bericht bewerten lassen, bevor veröffentlicht wird. Geändert wird nichts.
			frm.add_custom_button(__("Prüfstand bewerten"), () =>
				frappe.call({ method: "tc_backoffice.plattform.pruefstand_bewerten", args: { name: frm.doc.name }, freeze: true }).then((r) => {
					const e = r.message || { pruefungen: [] };
					const esc = frappe.utils.escape_html;
					const zeilen = e.pruefungen
						.map((p) => `<tr><td>${esc(p.pruefung)}</td><td>${esc(p.ist)}</td><td>${esc(p.soll)}</td><td>${p.erfuellt ? __("Erreicht") : __("Verfehlt")}</td></tr>`)
						.join("");
					frappe.msgprint({
						title: __("Ergebnis des Prüfstands") + ": " + (e.gruen ? __("Bestanden") : __("Nicht bestanden")),
						indicator: e.gruen ? "green" : "red",
						message: `<p>${esc(e.text)}</p><table class="table table-bordered"><thead><tr><th>${__("Prüfung")}</th><th>${__("Ergebnis")}</th><th>${__("Ziel")}</th><th>${__("Stand")}</th></tr></thead><tbody>${zeilen}</tbody></table>`,
					});
				})
			);
		}
		if (entwurf && !frm.is_dirty()) {
			frm.add_custom_button(__("Veröffentlichen"), () => aufruf("veroeffentlichen", "Diese Fassung für alle Träger veröffentlichen? Sie gilt ab der nächsten Nachricht an Smart."));
		}
		if (frm.doc.zustand === "Veröffentlicht" && !frm.doc.geltend && frm.doc.nummer) {
			// Wie in der Plattform: „Zurück zu dieser Fassung“ mit Rückfrage „Auf frühere Fassung zurückgehen“
			frm.add_custom_button(__("Zurück zu dieser Fassung"), () => {
				const d = new frappe.ui.Dialog({
					title: __("Auf frühere Fassung zurückgehen"),
					fields: [{ fieldtype: "HTML", options: `<p>${__("Der Text der Fassung {0} wird als neue Fassung veröffentlicht und gilt ab der nächsten Nachricht.", [frm.doc.nummer])}</p>` }],
					primary_action_label: __("Zurückgehen"),
					primary_action: () => {
						d.hide();
						frappe.call({ method: "tc_backoffice.plattform.zurueckfallen", args: { name: frm.doc.name }, freeze: true }).then(() => {
							frappe.show_alert({ message: __("Die frühere Fassung gilt wieder."), indicator: "green" });
							frm.reload_doc();
						});
					},
				});
				d.show();
			});
		}
	},
});
