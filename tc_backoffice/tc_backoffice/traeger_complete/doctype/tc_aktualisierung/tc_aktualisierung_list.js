// Liste „Angekündigte Aktualisierungen“ wie in der Plattform: Beschreibung, Hinweis „So sehen es die Träger“ und der
// Vorlauf der Ankündigung (Plattform-Einstellung) über der Liste.
var TCA_LISTE = "tc_backoffice.neuigkeiten.";

function tcaVorlaufText(stunden) {
	return stunden === 1 ? __("1 Stunde vor Beginn") : __("{0} Stunden vor Beginn", [stunden]);
}

function tcaVorlaufBearbeiten(listview, stunden) {
	const d = new frappe.ui.Dialog({
		title: __("Vorlauf der Ankündigung bearbeiten"),
		fields: [{
			fieldtype: "Int", fieldname: "stunden", label: __("Vorlauf der Ankündigung") + " (" + __("Std.") + ")", reqd: 1, default: stunden,
			description: __("Ganze Stunden von 1 bis 168. Empfohlen sind 24 Stunden (vorläufig, Bestätigung offen)."),
		}],
		primary_action_label: __("Speichern"),
		primary_action(werte) {
			if (!Number.isInteger(werte.stunden) || werte.stunden < 1 || werte.stunden > 168) {
				frappe.msgprint(__("Bitte ganze Stunden von 1 bis 168 angeben."));
				return;
			}
			frappe.call({ method: TCA_LISTE + "vorlauf_speichern", args: { stunden: werte.stunden }, freeze: true }).then(() => {
				d.hide();
				frappe.show_alert({ message: __("Vorlauf gespeichert"), indicator: "green" });
				tcaKopf(listview);
			});
		},
	});
	d.show();
}

function tcaKopf(listview) {
	frappe.call(TCA_LISTE + "wartung_uebersicht").then((r) => {
		const d = r.message || {};
		let $kopf = listview.page.main.find("[data-tc-kopf]");
		if (!$kopf.length) $kopf = $("<div data-tc-kopf class='px-3 pt-3'></div>").prependTo(listview.page.main);
		const vorschau = d.aktiv
			? `<div class="alert alert-info small mb-2"><strong>${__("So sehen es die Träger:")}</strong> ${frappe.utils.escape_html(d.aktiv.vorschau)}</div>`
			: `<p class="text-muted small mb-2">${__("Keine Aktualisierung angekündigt.")}</p>`;
		$kopf.html(`
			<p class="text-muted small mb-2">${__("Angekündigte Aktualisierungen erscheinen bei allen Trägern als Hinweisband und in der Glocke.")}</p>
			${vorschau}
			<p class="small mb-0">${__("Vorlauf der Ankündigung")}: <strong>${tcaVorlaufText(d.vorlauf)}</strong>
			${d.darf ? `<button class="btn btn-xs btn-default ml-2" data-tc-vorlauf>${__("Bearbeiten")}</button>` : ""}</p>`);
		$kopf.find("[data-tc-vorlauf]").on("click", () => tcaVorlaufBearbeiten(listview, d.vorlauf));
	});
}

frappe.listview_settings["TC Aktualisierung"] = {
	add_fields: ["zustand"],
	get_indicator(doc) {
		const farbe = { Entwurf: "gray", "Angekündigt": "blue", "Zurückgenommen": "red", Ersetzt: "gray" };
		return [__(doc.zustand), farbe[doc.zustand] || "gray", "zustand,=," + doc.zustand];
	},
	onload(listview) {
		tcaKopf(listview);
	},
	refresh(listview) {
		tcaKopf(listview);
	},
};
