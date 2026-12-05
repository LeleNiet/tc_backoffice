// Pakete: Stand beim Öffnen aus dem Produkt; Haken wie in der Plattform (kleineres Paket im größeren).
const TC_STUFEN = ["basic", "premium", "ultra"];

frappe.ui.form.on("TC Pakete", {
	setup(frm) {
		// Hauptknopf wie in der Plattform; Frappe setzt ihn bei jeder Änderung neu, deshalb danach wieder umbenennen
		$(frm.wrapper).on("dirty", () => {
			tc_hauptknopf(frm);
			tc_speicherstand(frm);
		});
	},
	onload(frm) {
		frappe.call({ method: "tc_backoffice.plattform.abholen", args: { was: "pakete" } }).then((r) => {
			if (r.message && !frm.is_dirty()) frm.reload_doc();
		});
	},
	refresh(frm) {
		frm.set_df_property("funktionen", "cannot_add_rows", 1);
		frm.set_df_property("funktionen", "cannot_delete_rows", 1);
		frm.set_df_property("grund", "cannot_add_rows", 1);
		frm.set_df_property("grund", "cannot_delete_rows", 1);
		frm.set_intro(__("Drei Pakete mit festen Grundfunktionen und Zusatzfunktionen. Pakete enthalten nur Funktionen, keine Beträge; Preise folgen im Abrechnungsmodul."), "blue");
		const farbe = { "Im Produkt": "green", "Wird übergeben": "orange", Fehler: "red" }[frm.doc.uebergabe];
		if (farbe) frm.dashboard.set_headline_alert(__(frm.doc.uebergabe) + (frm.doc.letzter_fehler ? `: ${frappe.utils.escape_html(frm.doc.letzter_fehler)}` : ""), farbe);
		if (frm.doc.altbestand > 0) {
			frm.dashboard.add_comment(__("{0} Träger haben noch ein bisheriges Paket oder Sonderfunktionen. Wählen Sie in der Trägerakte eines der drei Pakete.", [frm.doc.altbestand]), "yellow", true);
		}
		// Hinweise wie über der Tabelle der Plattform; die Grundfunktionen sind eingeklappt, deshalb die Zahl im Titel
		const kopf = frm.fields_dict.grund_section.head;
		if (kopf) {
			kopf.find(".tc-anzahl").remove();
			$(`<span class="tc-anzahl text-muted small ml-2"></span>`)
				.text(__("{0} Funktionen, fest in jedem Paket", [(frm.doc.grund || []).length]))
				.insertBefore(kopf.find(".collapse-indicator"));
		}
		frm.set_df_property("funktionen", "description",
			__("Was im kleineren Paket ist, ist auch im größeren. Geänderte Haken gelten ab dem nächsten Monatsersten ({0}).", [tc_monatserster()]));
		frm.add_custom_button(__("Aus dem Produkt laden"), () =>
			frappe.call({ method: "tc_backoffice.plattform.abholen", args: { was: "pakete" }, freeze: true }).then(() => frm.reload_doc())
		);
		frm.add_custom_button(__("Preisänderungen"), () => frappe.set_route("List", "TC Preisaenderung"));
		if (frm.perm[0] && frm.perm[0].write) {
			TC_STUFEN.forEach((p) =>
				frm.add_custom_button(__("Name ändern: {0}", [frm.doc[`${p}_name`] || p]), () => tc_umbenennen(frm, p), __("Name ändern"))
			);
		}
		// Spaltenköpfe der Tabelle mit den Namen der Pakete
		const grid = frm.fields_dict.funktionen.grid;
		TC_STUFEN.forEach((p) => grid.update_docfield_property(p, "label", frm.doc[`${p}_name`] || p));
		if (!frm.is_dirty()) frm.tc_gespeichert = tc_haken(frm);
		tc_hauptknopf(frm);
		tc_speicherstand(frm);
	},
	validate(frm) {
		// Speichern fragt wie in der Plattform „Gilt ab“; erst die Antwort im Fenster speichert wirklich
		if (frm.tc_gilt_ab) return;
		frappe.validated = false;
		tc_speichern_fragen(frm);
	},
	after_save(frm) {
		const meldung = frm.tc_meldung;
		frm.tc_gilt_ab = frm.tc_meldung = null;
		tcp.uebergabeAbwarten(frm, meldung);
	},
});

// Nächster Monatserster wie die Plattform (platformMonthStart), als Datum zum Lesen
function tc_monatserster() {
	return frappe.datetime.str_to_user(frappe.datetime.add_months(frappe.datetime.month_start(), 1));
}

// Gespeicherte Haken je Paket als Vergleichswert (Grundfunktionen zählen mit, weil der Haken „Grundfunktion“ verschiebt)
function tc_haken(frm) {
	const zeilen = [...(frm.doc.grund || []).map((z) => `${z.funktion}:fest`), ...(frm.doc.funktionen || []).map((z) => `${z.funktion}:${TC_STUFEN.map((p) => (z[p] ? 1 : 0)).join("")}`)];
	return zeilen.sort().join(",");
}

function tc_haken_geaendert(frm) {
	return frm.tc_gespeichert !== undefined && tc_haken(frm) !== frm.tc_gespeichert;
}

function tc_hauptknopf(frm) {
	if (!(frm.perm[0] && frm.perm[0].write)) return;
	// Ohne Rückgabewert: sonst bliebe der Knopf belegt, solange das Fenster „Gilt ab“ offen ist
	frm.page.set_primary_action(__("Änderungen speichern"), () => { frm.save(); });
}

function tc_speicherstand(frm) {
	const feld = frm.fields_dict.speicherstand;
	if (!feld) return;
	let text = __("Gespeicherter Stand");
	if (tc_haken_geaendert(frm)) text = __("Nicht gespeicherte Änderungen");
	else if (frm.doc.geplant) text = __("Geänderte Haken gelten ab {0}", [tc_geplant_ab(frm)]);
	feld.$wrapper.html(`<p class="text-muted small" role="status">${frappe.utils.escape_html(text)}</p>`);
}

// Tag der geplanten Haken aus „Schon gespeichert, gilt später“ („Premium ab 01.01.2027, …“)
function tc_geplant_ab(frm) {
	const treffer = (frm.doc.geplant || "").match(/\d{2}\.\d{2}\.\d{4}/);
	return treffer ? treffer[0] : tc_monatserster();
}

function tc_speichern_fragen(frm) {
	const geaendert = tc_haken_geaendert(frm);
	// Ohne geänderte Haken zieht Speichern nur geplante Haken vor, also nur „Sofort“ (wie startsOnChoices)
	if (!geaendert && !frm.doc.geplant) {
		frappe.msgprint(__("Es gibt nichts zu speichern."));
		return;
	}
	const ab = __("Ab {0}", [tc_monatserster()]);
	const wahl = geaendert ? [ab, __("Sofort")] : [__("Sofort")];
	const d = new frappe.ui.Dialog({
		title: __("Änderungen speichern"),
		fields: [{ fieldname: "gilt_ab", fieldtype: "Select", label: __("Gilt ab"), options: wahl.join("\n"), default: wahl[0], reqd: 1 }],
		primary_action_label: __("Speichern"),
		primary_action(werte) {
			d.hide();
			const sofort = werte.gilt_ab === __("Sofort");
			frm.tc_gilt_ab = sofort ? "Sofort" : "Ab dem nächsten Monatsersten";
			frm.tc_meldung = sofort ? __("Gespeichert. Die Änderungen gelten ab sofort.") : __("Gespeichert. Die Änderungen gelten ab {0}.", [tc_monatserster()]);
			frm.doc.gilt_ab = frm.tc_gilt_ab;
			frm.dirty();
			frm.save().catch(() => { frm.tc_gilt_ab = frm.tc_meldung = null; });
		},
	});
	d.show();
}

// „Name ändern“ wie in der Plattform: eigenes Fenster, gilt sofort, ohne die ungespeicherten Haken
function tc_umbenennen(frm, paket) {
	if (frm.is_dirty()) {
		frappe.msgprint(__("Bitte speichern oder verwerfen Sie zuerst die geänderten Haken."));
		return;
	}
	const d = new frappe.ui.Dialog({
		title: __("Name des Pakets ändern"),
		fields: [
			{ fieldname: "name", fieldtype: "Data", label: __("Name"), reqd: 1, length: 80, default: frm.doc[`${paket}_name`] },
			{ fieldname: "beschreibung", fieldtype: "Small Text", label: __("Beschreibung"), default: frm.doc[`${paket}_beschreibung`] },
		],
		primary_action_label: __("Speichern"),
		primary_action(werte) {
			frappe.call({
				method: "tc_backoffice.plattform.paket_umbenennen",
				args: { paket, name: werte.name, beschreibung: werte.beschreibung || "" },
				freeze: true,
			}).then(() => {
				d.hide();
				frm.reload_doc().then(() => tcp.uebergabeAbwarten(frm, __("Der Name ist gespeichert.")));
			});
		},
	});
	d.show();
}

frappe.ui.form.on("TC Paket Funktion", {
	basic(frm, cdt, cdn) { tc_haken_folgen(frm, cdt, cdn, "basic"); },
	premium(frm, cdt, cdn) { tc_haken_folgen(frm, cdt, cdn, "premium"); },
	ultra(frm, cdt, cdn) { tc_haken_folgen(frm, cdt, cdn, "ultra"); },
	fest(frm, cdt, cdn) { if (locals[cdt][cdn].fest) tc_verschieben(frm, cdt, cdn, "grund"); },
	funktionen_remove(frm) { tc_speicherstand(frm); },
});

frappe.ui.form.on("TC Grundfunktion", {
	fest(frm, cdt, cdn) { if (!locals[cdt][cdn].fest) tc_verschieben(frm, cdt, cdn, "funktionen"); },
});

// Bereiche wie auf der Seite „Pakete“ der Plattform
const TC_BEREICHE = { personal: "Personal", teilnehmende: "Teilnehmende", vertrieb: "Vertrieb und Vermittlung", anbindung: "Website und Anbindungen", ki: "KI" };

function tc_verschieben(frm, cdt, cdn, ziel) {
	// Haken „Grundfunktion“: Zeile wechselt die Tabelle. Neue Zusatzfunktion zunächst nur in Ultra; die Reihenfolge ordnet das Speichern.
	const zeile = locals[cdt][cdn];
	const werte = { bezeichnung: zeile.bezeichnung, funktion: zeile.funktion, bereich_zusatz: zeile.bereich_zusatz };
	if (ziel === "grund") frm.add_child("grund", { ...werte, fest: 1 });
	else frm.add_child("funktionen", { ...werte, fest: 0, gruppe: TC_BEREICHE[zeile.bereich_zusatz] || __("Weitere Funktionen"), basic: 0, premium: 0, ultra: 1 });
	const quelle = ziel === "grund" ? "funktionen" : "grund";
	frm.doc[quelle] = frm.doc[quelle].filter((z) => z.name !== cdn);
	frm.doc[quelle].forEach((z, i) => { z.idx = i + 1; });
	frm.refresh_field("grund");
	frm.refresh_field("funktionen");
	frm.dirty();
	frappe.show_alert({
		message: ziel === "grund" ? __("{0} ist jetzt Grundfunktion.", [werte.bezeichnung]) : __("{0} ist jetzt Zusatzfunktion, zunächst nur in Ultra.", [werte.bezeichnung]),
		indicator: "blue",
	});
}

function tc_haken_folgen(frm, cdt, cdn, stufe) {
	const zeile = locals[cdt][cdn];
	const i = TC_STUFEN.indexOf(stufe);
	// An: auch in allen größeren Paketen. Aus: auch in allen kleineren.
	const betroffen = zeile[stufe] ? TC_STUFEN.slice(i + 1) : TC_STUFEN.slice(0, i);
	betroffen.forEach((p) => { if (zeile[p] !== zeile[stufe]) frappe.model.set_value(cdt, cdn, p, zeile[stufe]); });
}
