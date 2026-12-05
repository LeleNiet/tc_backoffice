frappe.listview_settings["TC Paket"] = {
	hide_name_column: true,
	onload(liste) {
		frappe.call({ method: "tc_backoffice.plattform.abholen", args: { was: "pakete" } }).then((r) => {
			if (r.message) liste.refresh();
		});
	},
	get_indicator(doc) {
		const farbe = { "Im Produkt": "green", "Wird übergeben": "orange", Fehler: "red" }[doc.uebergabe] || "gray";
		return [__(doc.uebergabe || "Noch nicht abgeglichen"), farbe, `uebergabe,=,${doc.uebergabe}`];
	},
};
