// „Was ist neu?“ (Pflege) wie in der Plattform: Übergänge mit Rückfrage und genannter Folge, „Nur bei Funktion“ aus dem
// Produkt. Bearbeitet wird nur im Entwurf; der Server prüft Recht, Zustand und Stand erneut.
var TCN = "tc_backoffice.neuigkeiten.";

function tcnFunktion(frm, schluessel) {
	const f = (frm._tcn_funktionen || []).find((x) => x.value === schluessel);
	return f ? f.label : schluessel;
}

function tcnUebergang(frm, { methode, knopf, titel, text, fertig, gefahr }) {
	const d = new frappe.ui.Dialog({
		title: titel,
		fields: [{ fieldtype: "HTML", fieldname: "folge", options: `<p>${frappe.utils.escape_html(text)}</p>` }],
		primary_action_label: knopf,
		primary_action() {
			frappe.call({
				method: TCN + methode,
				args: { name: frm.doc.name, stand: frm.doc.modified },
				freeze: true,
				callback() {
					d.hide();
					frappe.show_alert({ message: fertig, indicator: "green" });
					frm.reload_doc();
				},
				// Inzwischen geändert: Meldung des Servers, danach den aktuellen Stand zeigen
				error() {
					d.hide();
					frm.reload_doc();
				},
			});
		},
	});
	if (gefahr) d.get_primary_btn().removeClass("btn-primary").addClass("btn-danger");
	d.show();
}

function tcnKatalog(frm) {
	// Ohne Liste der Funktionen bleibt die Auswahl aus (wie in der Plattform); ein gespeicherter Wert bleibt sichtbar
	frm.toggle_display("funktion", !!((frm._tcn_funktionen || []).length || frm.doc.funktion));
	frm.set_intro("");
	if (frm._tcn_katalogfehler) {
		frm.set_intro(__("Die Liste der Funktionen konnte nicht geladen werden. Ohne sie lässt sich ein Eintrag nicht an eine Funktion binden; neue Einträge gelten dann für alle Träger."), "orange");
	}
}

frappe.ui.form.on("TC Neuigkeit", {
	onload(frm) {
		frappe.call(TCN + "funktionen").then((r) => {
			const antwort = r.message || {};
			frm._tcn_funktionen = (antwort.funktionen || []).map((f) => ({ value: f.schluessel, label: f.name || f.schluessel }));
			frm._tcn_katalogfehler = !!antwort.fehler;
			frm.set_df_property("funktion", "options", frm._tcn_funktionen);
			tcnKatalog(frm);
		});
	},
	before_save(frm) {
		frm._tcn_neu = frm.is_new();
	},
	after_save(frm) {
		if (frm._tcn_neu) frappe.show_alert({ message: __("Als Entwurf gespeichert"), indicator: "green" });
	},
	refresh(frm) {
		const entwurf = frm.doc.zustand === "Entwurf";
		["art", "titel", "text", "funktion"].forEach((f) => frm.set_df_property(f, "read_only", entwurf ? 0 : 1));
		tcnKatalog(frm);
		if (frm.is_new() || !frm.perm[0]?.write || frm.is_dirty()) return;
		const titel = frm.doc.titel;
		if (entwurf) {
			frm.add_custom_button(__("Veröffentlichen"), () => tcnUebergang(frm, {
				methode: "veroeffentlichen", knopf: __("Veröffentlichen"), titel: __("Eintrag veröffentlichen?"), fertig: __("Veröffentlicht"),
				text: frm.doc.funktion
					? __("„{0}“ erscheint sofort bei allen Trägern mit der Funktion „{1}“.", [titel, tcnFunktion(frm, frm.doc.funktion)])
					: __("„{0}“ erscheint sofort bei allen Trägern.", [titel]),
			}));
		}
		if (frm.doc.zustand === "Veröffentlicht") {
			frm.add_custom_button(__("Zurückziehen"), () => tcnUebergang(frm, {
				methode: "zurueckziehen", knopf: __("Zurückziehen"), titel: __("Eintrag zurückziehen?"), fertig: __("Zurückgezogen"), gefahr: true,
				text: __("„{0}“ verschwindet sofort bei allen Trägern. Der Eintrag bleibt hier als „Zurückgezogen“ erhalten und lässt sich wieder zum Entwurf machen.", [titel]),
			}));
		}
		if (frm.doc.zustand === "Zurückgezogen") {
			frm.add_custom_button(__("Wieder zum Entwurf"), () => tcnUebergang(frm, {
				methode: "wieder_entwurf", knopf: __("Wieder zum Entwurf"), titel: __("Wieder zum Entwurf machen?"), fertig: __("Der Eintrag ist wieder ein Entwurf."),
				text: __("„{0}“ bleibt für alle Träger unsichtbar und lässt sich wieder bearbeiten. Beim erneuten Veröffentlichen erscheint der Eintrag bei allen Mitarbeitern wieder als ungelesen.", [titel]),
			}));
		}
	},
});
