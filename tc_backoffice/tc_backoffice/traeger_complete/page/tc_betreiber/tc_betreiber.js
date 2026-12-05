// Seite „Betreiberkonten“ wie in der Plattform: Liste der Konten, Deaktivieren. Neue Konten richtet der Betrieb
// über einen Einrichtungslink ein (nicht über das Backoffice).
const TCB_ZWEI = { app: "App", passkey: "Passkey", keiner: "Keiner" };

frappe.pages["tc-betreiber"].on_page_load = function (wrapper) {
	wrapper.tcb = tcp.seite(wrapper, __("Betreiberkonten"));
	wrapper.tcb.deaktivierte = false;
};

frappe.pages["tc-betreiber"].on_page_show = function (wrapper) {
	tcbLaden(wrapper.tcb);
};

function tcbLaden(s) {
	const { $inhalt } = s;
	tcp.laden($inhalt);
	frappe.call("tc_backoffice.plattform_verwaltung.betreiber").then((r) => {
		const d = r.message || {};
		const zeichnen = () => {
			$inhalt.html(
				tcp.kopf({ symbol: "users", titel: __("Betreiberkonten"), beschreibung: tcp.esc(__("Konten des Betreibers. Neue Konten richtet der Betrieb über einen Einrichtungslink ein. Das letzte aktive Konto lässt sich nicht deaktivieren.")) }) +
					`<div class="tcp-flaeche"><div class="tcp-liste"></div></div>`
			);
			const zeilen = (d.konten || []).filter((k) => s.deaktivierte || k.aktiv);
			tcp.tabelle($inhalt.find(".tcp-liste"), zeilen, [
				{ id: "name", titel: __("Name"), haupt: true, zelle: (k) => `${tcp.esc(k.name)}${k.eigenes ? `<br><small class="tcp-gedaempft">· ${tcp.esc(__("Konto des Backoffice"))}</small>` : ""}` },
				{ id: "email", titel: __("E-Mail-Adresse"), zelle: (k) => tcp.esc(k.email) },
				{ id: "zwei", titel: __("Zwei-Faktor"), zelle: (k) => tcp.esc(__(TCB_ZWEI[k.zwei_faktor] || k.zwei_faktor || "–")) },
				{ id: "zuletzt", titel: __("Zuletzt angemeldet"), zelle: (k) => (k.zuletzt_angemeldet ? `${tcp.zeitpunkt(k.zuletzt_angemeldet)} ${tcp.esc(__("Uhr"))}` : "–") },
				{ id: "zustand", titel: __("Zustand"), zelle: (k) => (k.aktiv ? tcp.kapsel(__("Aktiv"), "erfolg") : tcp.kapsel(__("Deaktiviert"), "aus")) },
			], {
				suche: (k, q) => `${k.name} ${k.email}`.toLocaleLowerCase("de").includes(q),
				suchtext: __("Suchen"),
				einheit: [__("Konto"), __("Konten")],
				werkzeuge: `<label class="tcp-schalter"><input type="checkbox" class="tcb-deaktivierte"${s.deaktivierte ? " checked" : ""}> ${tcp.esc(__("Deaktivierte anzeigen"))}</label>`,
				menue: (k) => (d.darf_pflegen && k.aktiv && !k.eigenes
					? [{ text: __("Deaktivieren"), gefahr: true, aktion: () => frappe.confirm(__("{0} deaktivieren? Die Person kann sich danach nicht mehr anmelden.", [tcp.esc(k.name)]), () =>
						frappe.call({ method: "tc_backoffice.plattform_verwaltung.betreiber_deaktivieren", args: { id: k.id }, freeze: true }).then(() => {
							frappe.show_alert({ message: __("Das Konto ist deaktiviert."), indicator: "green" });
							tcbLaden(s);
						})) }]
					: []),
			});
			$inhalt.find(".tcb-deaktivierte").on("change", (e) => {
				s.deaktivierte = e.target.checked;
				zeichnen();
			});
		};
		zeichnen();
	}, (e) => tcp.fehler($inhalt, e, () => tcbLaden(s)));
}
