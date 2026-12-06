// Seite „Nutzung“ wie in der Plattform (/plattform/nutzung): Summen und Tabelle je Träger aus dem täglichen Abgleich.
frappe.pages["tc-nutzung"].on_page_load = function (wrapper) {
	wrapper.tcn = tcp.seite(wrapper, __("Nutzung"));
};

frappe.pages["tc-nutzung"].on_page_show = function (wrapper) {
	const { $inhalt } = wrapper.tcn;
	tcp.laden($inhalt);
	frappe.call({ method: "tc_backoffice.plattform_verwaltung.nutzung", silent: true }).then((r) => {
		const d = r.message || {};
		const s = d.summe || {};
		$inhalt.html(
			tcp.kopf({ symbol: "chart", titel: __("Nutzung"), beschreibung: tcp.esc(__("Summen je Träger, ohne Personen und ohne Inhalte.")) }) +
				tcp.kennzahlen([
					{ titel: __("Träger"), wert: tcp.zahl(s.traeger || 0), symbol: "building", ton: "info" },
					{ titel: __("Aktive Mitarbeiterkonten"), wert: tcp.zahl(s.mitarbeitende || 0), symbol: "person", ton: "info" },
					{ titel: __("Aktive Teilnehmerkonten"), wert: tcp.zahl(s.teilnehmende || 0), symbol: "users", ton: "info" },
					{ titel: __("Aktive Standorte"), wert: tcp.zahl(s.standorte_anzahl || 0), symbol: "pin", ton: "info" },
				]) +
				`<div class="tcp-flaeche"><div class="tcp-liste"></div></div>`
		);
		tcp.tabelle($inhalt.find(".tcp-liste"), d.zeilen || [], [
			{ id: "traeger", titel: __("Träger"), haupt: true, zelle: (z) => tcp.esc(z.traeger) },
			{ id: "ma", titel: __("Mitarbeiterkonten"), zahl: true, breite: 170, zelle: (z) => tcp.zahl(z.mitarbeitende || 0) },
			{ id: "tn", titel: __("Teilnehmerkonten"), zahl: true, breite: 170, zelle: (z) => tcp.zahl(z.teilnehmende || 0) },
			{ id: "st", titel: __("Standorte"), zahl: true, breite: 130, zelle: (z) => tcp.zahl(z.standorte_anzahl || 0) },
		], {
			suche: (z, q) => `${z.traeger} ${z.kurzname || ""}`.toLocaleLowerCase("de").includes(q),
			suchtext: __("Suchen"),
			leer: __("Noch keine Träger vorhanden."),
			beschriftung: __("Nutzung je Träger"),
			summe: { titel: __("Summe aller Träger"), zeile: s },
			zeilenklick: (z) => (z.kunde ? frappe.set_route("Form", "Customer", z.kunde) : frappe.set_route("Form", "TC Mandantenstatus", z.name)),
		});
	}, (e) => tcp.fehler($inhalt, e, () => frappe.pages["tc-nutzung"].on_page_show(wrapper)));
};
