// BO-17: Beleg mit Original nebeneinander; Knöpfe nur für Auslesen, Prüfen und Entwurf. Gebucht wird in der Eingangsrechnung.
frappe.ui.form.on("TC Beleg", {
	refresh(frm) {
		zeige_original(frm);
		if (frm.is_new()) return;
		if (["Neu", "Fehler"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Auslesen"), () => aufrufen(frm, "auslesen"));
		}
		if (["Geprüft", "Prüfung offen"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Erneut prüfen"), () => aufrufen(frm, "pruefen"));
			frm.add_custom_button(__("Entwurf anlegen"), () => aufrufen(frm, "entwurf_anlegen"), null).addClass("btn-primary");
		}
		if (frm.doc.purchase_invoice) {
			frm.add_custom_button(__("Entwurf öffnen"), () => frappe.set_route("Form", "Purchase Invoice", frm.doc.purchase_invoice));
		}
		if (frm.doc.hinweise) {
			frm.dashboard.set_headline_alert(frappe.utils.escape_html(frm.doc.hinweise).replace(/\n/g, "<br>"), "orange");
		}
	},
	datei(frm) {
		zeige_original(frm);
	},
});

function aufrufen(frm, methode) {
	frm.call({ doc: frm.doc, method: methode, freeze: true }).then((r) => {
		frm.reload_doc();
		if (methode === "entwurf_anlegen" && r.message) {
			frappe.show_alert({ message: __("Entwurf {0} angelegt", [r.message]), indicator: "green" });
		}
	});
}

function zeige_original(frm) {
	const feld = frm.get_field("vorschau");
	if (!feld) return;
	const url = frm.doc.datei;
	if (!url) {
		feld.$wrapper.empty();
		return;
	}
	const sicher = encodeURI(url);
	const istBild = /\.(png|jpe?g|webp|gif)$/i.test(url);
	const inhalt = istBild
		? `<img src="${sicher}" alt="${__("Original")}" class="img-fluid">`
		: `<iframe src="${sicher}" title="${__("Original")}" width="100%" height="700" frameborder="0"></iframe>`;
	feld.$wrapper.html(inhalt);
}
