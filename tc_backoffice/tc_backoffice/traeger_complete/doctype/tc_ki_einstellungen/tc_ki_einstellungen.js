// KI: Smart, Schlüssel und Anweisungen wie in der Plattform; Stand beim Öffnen aus dem Produkt.
frappe.ui.form.on("TC KI Einstellungen", {
	onload(frm) {
		frappe.call({ method: "tc_backoffice.plattform.abholen", args: { was: "ki" } }).then((r) => {
			if (r.message && !frm.is_dirty()) frm.reload_doc();
		});
	},
	anbieter(frm) {
		// Wie in der Plattform: Warnung, solange von Bedrock (EU-Region) auf die Claude-API umgestellt, aber nicht gespeichert ist
		const wechsel = frm.tc_anbieter_gespeichert === "AWS Bedrock" && frm.doc.anbieter === "Claude-API";
		frm.set_df_property("anbieter", "description", wechsel ? __("Mit der Claude-API verarbeitet der Anbieter die Anfragen nicht mehr fest in einer Region der EU. Bitte prüfen Sie vorher Auftragsverarbeitung und Datenschutzhinweise der Träger.") : "");
	},
	refresh(frm) {
		if (!frm.is_dirty()) frm.tc_anbieter_gespeichert = frm.doc.anbieter;
		frm.trigger("anbieter");
		const modelle = JSON.parse(frm.doc.modelle || "[]").map((m) => ({ value: m.modell, label: m.name || m.modell }));
		frm.set_df_property("modell", "options", modelle);
		const farbe = { "Im Produkt": "green", "Wird übergeben": "orange", Fehler: "red" }[frm.doc.uebergabe];
		if (farbe) frm.dashboard.set_headline_alert(__(frm.doc.uebergabe) + (frm.doc.letzter_fehler ? `: ${frappe.utils.escape_html(frm.doc.letzter_fehler)}` : ""), farbe);
		frm.add_custom_button(__("Aus dem Produkt laden"), () =>
			frappe.call({ method: "tc_backoffice.plattform.abholen", args: { was: "alles" }, freeze: true }).then(() => frm.reload_doc())
		);
		frm.add_custom_button(__("Neue Fassung"), () =>
			frappe.call({ method: "tc_backoffice.plattform.neue_fassung", freeze: true }).then((r) => frappe.set_route("Form", "TC KI Anweisung", r.message)),
			__("Anweisungen")
		);
		frm.add_custom_button(__("Alle Fassungen"), () => frappe.set_route("List", "TC KI Anweisung"), __("Anweisungen"));
	},
});
