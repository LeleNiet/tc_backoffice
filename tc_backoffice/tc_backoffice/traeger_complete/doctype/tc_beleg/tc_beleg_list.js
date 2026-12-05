frappe.listview_settings["TC Beleg"] = {
	get_indicator(doc) {
		const farben = {
			Neu: "gray",
			Ausgelesen: "blue",
			"Geprüft": "blue",
			"Prüfung offen": "orange",
			"E-Rechnung": "purple",
			"Entwurf angelegt": "yellow",
			Gebucht: "green",
			Fehler: "red",
		};
		return [__(doc.status), farben[doc.status] || "gray", "status,=," + doc.status];
	},
};
