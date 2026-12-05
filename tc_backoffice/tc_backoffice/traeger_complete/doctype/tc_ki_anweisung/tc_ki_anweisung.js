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
		if (entwurf && !frm.is_dirty()) {
			frm.add_custom_button(__("Veröffentlichen"), () => aufruf("veroeffentlichen", "Diese Fassung für alle Träger veröffentlichen? Sie gilt ab der nächsten Nachricht an Smart."));
		}
		if (frm.doc.zustand === "Veröffentlicht" && !frm.doc.geltend && frm.doc.nummer) {
			frm.add_custom_button(__("Auf diese Fassung zurückfallen"), () => aufruf("zurueckfallen", "Den Text dieser Fassung als neue Fassung veröffentlichen?"));
		}
	},
});
