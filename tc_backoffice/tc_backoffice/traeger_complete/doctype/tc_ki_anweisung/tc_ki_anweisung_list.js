frappe.listview_settings["TC KI Anweisung"] = {
	onload(liste) {
		frappe.call({ method: "tc_backoffice.plattform.abholen", args: { was: "anweisungen" } }).then((r) => {
			if (r.message) liste.refresh();
		});
		liste.page.set_primary_action(__("Neue Fassung"), () =>
			frappe.call({ method: "tc_backoffice.plattform.neue_fassung", freeze: true }).then((r) => frappe.set_route("Form", "TC KI Anweisung", r.message))
		);
	},
	get_indicator(doc) {
		if (doc.geltend) return [__("Gilt jetzt"), "green", "geltend,=,1"];
		const farbe = { Entwurf: "gray", "Wird veröffentlicht": "orange", "Veröffentlicht": "blue", Fehler: "red" }[doc.zustand];
		return [__(doc.zustand), farbe, `zustand,=,${doc.zustand}`];
	},
};
