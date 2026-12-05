// Geplante Aktualisierung wie in der Plattform: Vorschau „So sehen es die Träger“, „Ankündigen“ (mit Rückfrage, wenn
// schon eine Aktualisierung angekündigt ist), „Zurücknehmen“ und der Vorlauf der Ankündigung. Der Server prüft erneut.
var TCA = "tc_backoffice.neuigkeiten.";

function tcaAktion(frm, methode, fertig) {
	return frappe.call({
		method: TCA + methode,
		args: { name: frm.doc.name, stand: frm.doc.modified },
		freeze: true,
		callback() {
			frappe.show_alert({ message: fertig, indicator: "green" });
			frm.reload_doc();
		},
		error() {
			frm.reload_doc();
		},
	});
}

function tcaRueckfrage({ titel, text, knopf, gefahr, aktion }) {
	const d = new frappe.ui.Dialog({
		title: titel,
		fields: [{ fieldtype: "HTML", fieldname: "folge", options: `<p>${frappe.utils.escape_html(text)}</p>` }],
		primary_action_label: knopf,
		primary_action() {
			d.hide();
			aktion();
		},
	});
	if (gefahr) d.get_primary_btn().removeClass("btn-primary").addClass("btn-danger");
	d.show();
}

function tcaVorschau(frm) {
	const beginn = frappe.datetime.str_to_obj(frm.doc.beginn);
	const ende = frappe.datetime.str_to_obj(frm.doc.ende);
	const zwei = (n) => String(n).padStart(2, "0");
	const tag = `${zwei(beginn.getDate())}.${zwei(beginn.getMonth() + 1)}.${beginn.getFullYear()}`;
	const zeit = (d) => `${zwei(d.getHours())}:${zwei(d.getMinutes())}`;
	return { tag, text: __("Geplante Aktualisierung am {0}, {1} bis {2} Uhr. {3}", [tag, zeit(beginn), zeit(ende), frm.doc.hinweis || ""]).trim() };
}

frappe.ui.form.on("TC Aktualisierung", {
	refresh(frm) {
		const entwurf = frm.doc.zustand === "Entwurf";
		["beginn", "ende", "hinweis"].forEach((f) => frm.set_df_property(f, "read_only", entwurf ? 0 : 1));
		frm.set_intro("");
		if (frm.doc.beginn && frm.doc.ende && ["Entwurf", "Angekündigt"].includes(frm.doc.zustand)) {
			frm.set_intro(`<strong>${__("So sehen es die Träger:")}</strong> ${frappe.utils.escape_html(tcaVorschau(frm).text)}`, "blue");
		}
		if (frm.is_new() || !frm.perm[0]?.write || frm.is_dirty()) return;
		if (entwurf) {
			frm.add_custom_button(__("Ankündigen"), () =>
				frappe.call(TCA + "wartung_uebersicht").then((r) => {
					const aktiv = r.message && r.message.aktiv;
					const ankuendigen = () => tcaAktion(frm, "ankuendigen", __("Angekündigt. Alle Träger sehen den Hinweis."));
					if (aktiv && aktiv.name !== frm.doc.name) {
						tcaRueckfrage({
							titel: __("Bestehende Ankündigung ersetzen?"), knopf: __("Ersetzen"), aktion: ankuendigen,
							text: __("Für den {0} ist schon eine Aktualisierung angekündigt. Es gibt immer nur eine Ankündigung; die neue ersetzt sie bei allen Trägern.", [aktiv.tag]),
						});
					} else {
						tcaRueckfrage({ titel: __("Aktualisierung ankündigen"), knopf: __("Ankündigen"), text: tcaVorschau(frm).text, aktion: ankuendigen });
					}
				})
			).addClass("btn-primary");
		}
		if (frm.doc.zustand === "Angekündigt") {
			frm.add_custom_button(__("Zurücknehmen"), () =>
				tcaRueckfrage({
					titel: __("Ankündigung zurücknehmen?"), knopf: __("Zurücknehmen"), gefahr: true,
					text: __("Der Hinweis zur Aktualisierung am {0} verschwindet bei allen Trägern.", [tcaVorschau(frm).tag]),
					aktion: () => tcaAktion(frm, "zuruecknehmen", __("Zurückgenommen")),
				})
			);
		}
	},
});
