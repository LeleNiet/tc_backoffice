frappe.listview_settings["TC Aktualisierung"] = {
	get_indicator(doc) {
		const farbe = { Entwurf: "gray", "Veröffentlicht": "green", Eingetragen: "blue", "Zurückgezogen": "orange", Abgesagt: "red", Ersetzt: "gray" };
		return [__(doc.zustand), farbe[doc.zustand] || "gray", "zustand,=," + doc.zustand];
	},
};
