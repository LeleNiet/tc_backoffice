// Plattform-Einstellungen: Stand beim Öffnen aus dem Produkt, Abschnitte wie auf der Seite „Pakete“ der Plattform.
frappe.ui.form.on("TC Plattform Einstellungen", {
	onload(frm) {
		frappe.call({ method: "tc_backoffice.plattform.abholen", args: { was: "einstellungen" } }).then((r) => {
			if (r.message && !frm.is_dirty()) frm.reload_doc();
		});
	},
	refresh(frm) {
		const farbe = { "Im Produkt": "green", "Wird übergeben": "orange", Fehler: "red" }[frm.doc.uebergabe];
		if (farbe) frm.dashboard.set_headline_alert(__(frm.doc.uebergabe) + (frm.doc.letzter_fehler ? `: ${frappe.utils.escape_html(frm.doc.letzter_fehler)}` : ""), farbe);
		frm.add_custom_button(__("Aus dem Produkt laden"), () =>
			frappe.call({ method: "tc_backoffice.plattform.abholen", args: { was: "einstellungen" }, freeze: true }).then(() => frm.reload_doc())
		);
		// Domains nur über „Domain sperren“ und „Entfernen“, wie in der Plattform (mit Prüfung der Eingabe)
		frm.set_df_property("domains", "cannot_add_rows", 1);
		frm.set_df_property("domains", "cannot_delete_rows", 1);
		const leer = !(frm.doc.domains || []).length;
		frm.set_df_property("domains", "description", leer
			? __("Keine Domain gesperrt. Automatische E-Mails gehen an alle Adressen.")
			: __("Höchstens 50 Domains. Ohne „@“, zum Beispiel „beispiel.de“."));
		frm.tc_vorher = { wetter: frm.doc.wetter, regel: frm.doc.paketwechsel_ab, domains: tc_domains(frm).join(",") };
		if (frm.perm[0] && frm.perm[0].write) {
			frm.add_custom_button(__("Domain sperren"), () => tc_domain_sperren(frm));
			// Frappe legt den Knopf je Beschriftung nur einmal an und zeigt ihn bei jedem Aufbau wieder
			frm.fields_dict.domains.grid.add_custom_button(__("Entfernen"), () => tc_domains_entfernen(frm)).addClass("btn-danger");
		}
	},
	after_save(frm) {
		const vorher = frm.tc_vorher || {};
		let meldung = null;
		if (vorher.wetter !== frm.doc.wetter) meldung = frm.doc.wetter === "An" ? __("Wetter eingeschaltet") : __("Wetter ausgeschaltet");
		else if (vorher.regel !== frm.doc.paketwechsel_ab) meldung = __("Regel gespeichert");
		else if (vorher.domains !== tc_domains(frm).join(",")) meldung = frm.tc_meldung || __("Gespeichert.");
		frm.tc_meldung = null;
		tcp.uebergabeAbwarten(frm, meldung || __("Gespeichert."));
	},
});

function tc_domains(frm) {
	return (frm.doc.domains || []).map((z) => z.domain);
}

// Wie die Plattform (mailsperre-logic.ts): Leerraum, führendes „@“ und abschließender Punkt fallen weg, klein
function tc_domain_vereinheitlichen(wert) {
	return (wert || "").trim().toLowerCase().replace(/^@/, "").replace(/\.$/, "");
}

const TC_DOMAIN = /^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]$/;

function tc_domain_sperren(frm) {
	const d = new frappe.ui.Dialog({
		title: __("Domain sperren"),
		fields: [{ fieldname: "domain", fieldtype: "Data", label: __("Domain"), reqd: 1, description: __("Ohne „@“, zum Beispiel „beispiel.de“.") }],
		primary_action_label: __("Sperren"),
		primary_action(werte) {
			const domain = tc_domain_vereinheitlichen(werte.domain);
			const fehler = !TC_DOMAIN.test(domain)
				? __("Bitte eine Domain wie „beispiel.de“ angeben.")
				: tc_domains(frm).includes(domain) ? __("Diese Domain ist schon gesperrt.") : null;
			if (fehler) {
				d.set_df_property("domain", "description", `<span class="text-danger">${frappe.utils.escape_html(fehler)}</span>`);
				return;
			}
			d.hide();
			frm.add_child("domains", { domain });
			frm.save();
		},
	});
	d.show();
}

function tc_domains_entfernen(frm) {
	const gewaehlt = frm.fields_dict.domains.grid.get_selected_children();
	if (!gewaehlt.length) {
		frappe.msgprint(__("Bitte wählen Sie zuerst die Domains aus, die nicht mehr gesperrt sein sollen."));
		return;
	}
	const namen = gewaehlt.map((z) => z.name);
	const text = gewaehlt.map((z) => z.domain).join(", ");
	frappe.confirm(__("Diese Domains entsperren: {0}?", [frappe.utils.escape_html(text)]), () => {
		frm.doc.domains = (frm.doc.domains || []).filter((z) => !namen.includes(z.name));
		frm.doc.domains.forEach((z, i) => { z.idx = i + 1; });
		frm.refresh_field("domains");
		frm.dirty();
		frm.tc_meldung = __("Gespeichert.");
		frm.save();
	});
}
