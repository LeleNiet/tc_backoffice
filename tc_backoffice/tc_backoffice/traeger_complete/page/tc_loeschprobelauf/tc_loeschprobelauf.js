// Seite „Löschprobelauf“ wie in der Plattform: zählt, was nach den Fristen fällig wäre; ändert nichts.
const TCL_BEHANDLUNG = { keep: "Behalten", delete: "Löschen", anonymize: "Anonymisieren", pseudonymize: "Pseudonymisieren" };

frappe.pages["tc-loeschprobelauf"].on_page_load = function (wrapper) {
	wrapper.tcl = tcp.seite(wrapper, __("Löschprobelauf"));
	wrapper.tcl.lauf = null;
};

frappe.pages["tc-loeschprobelauf"].on_page_show = function (wrapper) {
	tclZeichnen(wrapper.tcl);
};

function tclZeichnen(s) {
	const { $inhalt } = s;
	const lauf = s.lauf;
	const kopf = tcp.kopf({
		symbol: "trash",
		titel: __("Löschprobelauf"),
		beschreibung: tcp.esc(__("Der Probelauf zählt, was nach den Fristen fällig wäre. Er ändert nichts; gelöscht wird erst nach freigegebener Frist.")),
		aktionen: tcp.knopf(__("Probelauf starten"), { art: "haupt", aktion: "starten" }),
	});
	const inhalt = lauf && (lauf.tabellen || []).length
		? `<div class="tcp-flaeche"><p class="tcp-gedaempft">${tcp.esc(__("Probelauf vom {0}", [tcp.zeitpunkt(lauf.lauf_am)]))}</p><div class="tcp-liste"></div></div>`
		: `<div class="tcp-flaeche tcp-leerstand">${tcp.symbol("doc")}<strong>${tcp.esc(__("Noch kein Probelauf. „Probelauf starten“ zählt, was nach den Fristen fällig wäre."))}</strong></div>`;
	$inhalt.html(kopf + inhalt);
	if (lauf && (lauf.tabellen || []).length) {
		tcp.tabelle($inhalt.find(".tcp-liste"), lauf.tabellen, [
			{ id: "tabelle", titel: __("Tabelle"), haupt: true, zelle: (z) => `<code>${tcp.esc(z.tabelle)}</code>` },
			{ id: "behandlung", titel: __("Vorgesehene Behandlung"), zelle: (z) => tcp.esc(__(TCL_BEHANDLUNG[z.behandlung] || z.behandlung)) },
			{ id: "faellig", titel: __("Fällige Zeilen"), zahl: true, zelle: (z) => (z.faellig === null || z.faellig === undefined ? "–" : tcp.zahl(z.faellig)) },
			{ id: "stichtag", titel: __("Stichtag"), zelle: (z) => tcp.datum(z.stichtag) },
			{ id: "frist", titel: __("Frist"), zelle: (z) => (z.freigegeben ? tcp.kapsel(__("Freigegeben"), "erfolg") : z.faellig === null ? tcp.kapsel(__("Keine Frist"), "aus") : tcp.kapsel(__("Nicht freigegeben"), "warnung")) },
		], { einheit: [__("Tabelle"), __("Tabellen")] });
	}
	$inhalt.find('[data-aktion="starten"]').on("click", () =>
		frappe.call({ method: "tc_backoffice.plattform_verwaltung.loeschprobelauf", freeze: true }).then((r) => {
			s.lauf = r.message;
			tclZeichnen(s);
		})
	);
}
