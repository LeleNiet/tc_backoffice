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
					const wert = (w) => (w === true ? __("Ja") : w === false ? __("Nein") : w === null || w === undefined ? "–" : frappe.utils.escape_html(String(w)));
					const zeilen = e.pruefungen
						.map((p) => `<tr><td>${frappe.utils.escape_html(p.pruefung)}</td><td>${wert(p.ist)}</td><td>${wert(p.soll)}</td><td>${p.erfuellt ? __("Erreicht") : __("Verfehlt")}</td></tr>`)
						.join("");
					const text = e.gruen
						? __("Der Prüfstand hat alle Ziele erreicht. Sie können veröffentlichen.")
						: __("Der Prüfstand hat nicht alle Ziele erreicht. Veröffentlichen ist erst mit einem bestandenen Lauf möglich.");
					frappe.msgprint({
						title: __("Ergebnis des Prüfstands") + ": " + (e.gruen ? __("Bestanden") : __("Nicht bestanden")),
						indicator: e.gruen ? "green" : "red",
						message: `<p>${text}</p><table class="table table-bordered"><thead><tr><th>${__("Prüfung")}</th><th>${__("Ergebnis")}</th><th>${__("Ziel")}</th><th>${__("Stand")}</th></tr></thead><tbody>${zeilen}</tbody></table>`,
					});
				})
			);
		}
		if (entwurf && !frm.is_dirty()) {
			frm.add_custom_button(__("Veröffentlichen"), () => aufruf("veroeffentlichen", "Diese Fassung für alle Träger veröffentlichen? Sie gilt ab der nächsten Nachricht an Smart."));
		}
		if (frm.doc.zustand === "Veröffentlicht" && !frm.doc.geltend && frm.doc.nummer) {
			frm.add_custom_button(__("Auf diese Fassung zurückfallen"), () => aufruf("zurueckfallen", "Den Text dieser Fassung als neue Fassung veröffentlichen?"));
		}
	},
});
