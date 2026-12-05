// Liste „Einträge“ wie in der Plattform: Art, Titel, Nur bei Funktion, Zustand, zuletzt geändert; Beschreibung über der Liste.
frappe.listview_settings["TC Neuigkeit"] = {
	add_fields: ["zustand"],
	get_indicator(doc) {
		const farbe = { Entwurf: "gray", "Veröffentlicht": "green", "Zurückgezogen": "orange" };
		return [__(doc.zustand), farbe[doc.zustand] || "gray", "zustand,=," + doc.zustand];
	},
	formatters: {
		funktion: (wert) => wert || __("alle"),
	},
	onload(listview) {
		if (listview.page.main.find("[data-tc-beschreibung]").length) return;
		listview.page.main.prepend(
			`<p data-tc-beschreibung class="text-muted small px-3 pt-3 mb-0">${__("Einträge erscheinen bei allen Trägern unter Hilfe › Was ist neu?; mit „Nur bei Funktion“ nur dort, wo die Funktion eingeschaltet ist.")}</p>`
		);
	},
};
