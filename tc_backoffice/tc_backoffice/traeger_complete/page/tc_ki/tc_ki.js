// Seite „KI“ wie in der Plattform (/plattform/ki): Reiter Übersicht, Einstellungen, Meldungen, Rückmeldungen.
// /app/tc-ki/<reiter>. Daten live aus dem Produkt bzw. aus „TC KI Einstellungen“ (tc_backoffice.plattform_verwaltung).
const TCK = "tc_backoffice.plattform_verwaltung.";
const TCK_REITER = [
	{ id: "uebersicht", text: __("Übersicht"), titel: __("KI"), beschreibung: __("Nutzung und Kosten von Smart je Träger, ohne Personen und ohne Chatinhalte.") },
	{ id: "einstellungen", text: __("Einstellungen"), titel: __("KI-Einstellungen"), beschreibung: __("Smart für alle Träger; Änderungen gelten ab der nächsten Nachricht.") },
	{ id: "meldungen", text: __("Meldungen"), titel: __("Gemeldete Antworten"), beschreibung: __("Antworten von Smart, die Konten zur Prüfung gemeldet haben.") },
	{ id: "rueckmeldungen", text: __("Rückmeldungen"), titel: __("Rückmeldungen über Smart"), beschreibung: __("Fehler, fehlende Funktionen und Fragen aus den Trägern, bereinigt und ohne Personen.") },
];
const TCK_GRUND = {
	sachlich_falsch: "Sachlich falsch", unvollstaendig: "Unvollständig", nicht_hilfreich: "Nicht hilfreich",
	falsche_aktion: "Falsche Aktion vorgeschlagen", ton_unpassend: "Ton unpassend", sonstiges: "Sonstiges",
};
const TCK_ART = { fehler: "Fehler", fehlende_funktion: "Fehlende Funktion", bedienung_unklar: "Bedienung unklar", frage: "Frage" };
const TCK_ZUSTAND = {
	NEU: ["Neu", "info"], ANGENOMMEN: ["Angenommen", "warten"], ERLEDIGT: ["Erledigt", "erfolg"],
	ABGELEHNT: ["Abgelehnt", "fehler"], ZURUECKGEZOGEN: ["Zurückgezogen", "aus"],
};
const TCK_ABLEHNUNG = { nicht_umsetzbar: "Nicht umsetzbar", doppelt: "Doppelt", kein_fehler: "Kein Fehler", sonstiges: "Sonstiges" };
const TCK_PAKET = { basic: "Basic", premium: "Premium", ultra: "Ultra" };

frappe.pages["tc-ki"].on_page_load = function (wrapper) {
	const { $inhalt } = tcp.seite(wrapper, __("KI"));
	wrapper.tck = { $inhalt, erledigte: false, filter: {} };
};

frappe.pages["tc-ki"].on_page_show = function (wrapper) {
	const reiter = TCK_REITER.find((r) => r.id === frappe.get_route()[1]) || TCK_REITER[0];
	const s = wrapper.tck;
	s.reiter = reiter;
	s.$inhalt.html(
		tcp.kopf({ symbol: "spark", titel: reiter.titel, beschreibung: tcp.esc(reiter.beschreibung) }) +
			tcp.reiter(TCK_REITER.map((r) => ({ id: r.id, text: r.text, href: `/app/tc-ki/${r.id}` })), reiter.id) +
			`<div class="tck-inhalt tcp-seite-teil"></div>`
	);
	s.$teil = s.$inhalt.find(".tck-inhalt");
	({ uebersicht: tckUebersicht, einstellungen: tckEinstellungen, meldungen: tckMeldungen, rueckmeldungen: tckRueckmeldungen })[reiter.id](s);
};

// --- Übersicht -----------------------------------------------------------------------------

function tckUebersicht(s) {
	tcp.laden(s.$teil);
	frappe.call(TCK + "ki_uebersicht").then((r) => {
		const d = r.message || {};
		const summe = d.summe || {};
		const vor = d.vormonat || {};
		const zeilen = d.je_traeger || [];
		const gesamt = Math.max(1, ...zeilen.map((z) => z.anfragen || 0));
		const verlauf = d.verlauf || [];
		const hoechst = Math.max(1, ...verlauf.map((x) => x.anfragen || 0));
		s.$teil.html(
			(d.global_aktiv ? "" : tcp.hinweis(tcp.esc(__("Smart ist für alle Träger ausgeschaltet.")), "warnung")) +
				tcp.kennzahlen([
					{ titel: __("Anfragen diesen Monat"), wert: tcp.zahl(summe.anfragen || 0), zusatz: [__("Vormonat: {0}", [tcp.zahl(vor.anfragen || 0)])] },
					{ titel: __("Kosten diesen Monat"), wert: tcp.dollar(summe.kosten_mikro_usd), zusatz: [__("Vormonat: {0}", [tcp.dollar(vor.kosten_mikro_usd)]), d.global_modell || __("Kein Modell")] },
					{ titel: __("Träger mit Nutzung"), wert: __("{0} von {1}", [d.traeger_mit_nutzung || 0, d.traeger_gesamt || 0]), zusatz: [__("Mindestens eine Anfrage im Monat")] },
					{ titel: __("Websuchen diesen Monat"), wert: tcp.zahl(summe.websuchen || 0), zusatz: [__("Nur auf freigegebenen Fachquellen")] },
				]) +
				`<div class="tcp-liste tck-tabelle"></div>` +
				tcp.karte({
					symbol: "chart",
					titel: __("Anfragen pro Tag"),
					inhalt: `<div class="tcp-verlauf">${verlauf.map((x, i) => `<div class="tcp-verlauf-tag${i === verlauf.length - 1 ? " tcp-heute" : ""}" title="${tcp.esc(x.anfragen)}"><span class="tcp-verlauf-balken" data-hoehe="${Math.round(((x.anfragen || 0) / hoechst) * 100)}"></span><small>${tcp.esc(frappe.datetime.str_to_user(x.tag).slice(0, 6))}</small></div>`).join("")}</div>`,
				})
		);
		s.$teil.find(".tcp-verlauf-balken").each((_, el) => el.style.setProperty("--hoehe", `${$(el).data("hoehe")}px`));
		tcp.tabelle(s.$teil.find(".tck-tabelle"), zeilen, [
			{ id: "traeger", titel: __("Träger"), haupt: true, zelle: (z) => tcp.esc(z.name) },
			{ id: "paket", titel: __("Paket"), breite: 90, zelle: (z) => tcp.esc(TCK_PAKET[z.paket] || "–") },
			{ id: "modell", titel: __("Modell"), breite: 170, zelle: (z) => (z.aktiv ? tcp.esc(z.modell || "") : tcp.kapsel(__("Aus"), "aus")) },
			{ id: "anfragen", titel: __("Anfragen (Monat)"), zahl: true, breite: 150, zelle: (z) => tcp.zahl(z.anfragen || 0) },
			{ id: "kosten", titel: __("Kosten"), zahl: true, breite: 100, zelle: (z) => tcp.dollar(z.kosten_mikro_usd) },
			{ id: "anteil", titel: __("Anteil"), breite: 250, zelle: (z) => `<span class="tcp-balken"><span data-breite="${Math.round(((z.anfragen || 0) / gesamt) * 100)}"></span></span>` },
		], {
			suche: (z, q) => (z.name || "").toLocaleLowerCase("de").includes(q),
			suchtext: __("Träger suchen"),
			leer: __("Es gibt noch keine Träger."),
			einheit: [__("Träger"), __("Träger")],
			menue: (z) => (z.kunde ? [{ text: __("Kunde öffnen"), aktion: () => frappe.set_route("Form", "Customer", z.kunde) }] : []),
		});
		const breiten = () => s.$teil.find("[data-breite]").each((_, el) => el.style.setProperty("width", `${$(el).data("breite")}%`));
		breiten();
		s.$teil.on("input", ".tcp-suche input", () => setTimeout(breiten));
	}, (e) => tcp.fehler(s.$teil, e, () => tckUebersicht(s)));
}

// --- Einstellungen -------------------------------------------------------------------------

function tckEinstellungen(s) {
	tcp.laden(s.$teil);
	frappe.call(TCK + "ki_einstellungen").then((r) => tckEinstellungenZeichnen(s, r.message), (e) => tcp.fehler(s.$teil, e, () => tckEinstellungen(s)));
}

function tckSpeichern(s, werte, meldung) {
	return frappe.call({ method: TCK + "ki_speichern", args: { werte }, freeze: true }).then((r) => {
		frappe.show_alert({ message: meldung, indicator: "green" });
		tckEinstellungenZeichnen(s, r.message);
	});
}

function tckEinstellungenZeichnen(s, d) {
	const w = d.werte || {};
	const pflegen = d.darf_pflegen;
	const stift = (aktion) => (pflegen ? `<button type="button" class="tcp-knopf tcp-symbolknopf tcp-klein" data-aktion="${aktion}" aria-label="${tcp.esc(__("Bearbeiten"))}">${tcp.symbol("pencil")}</button>` : "");
	const nieGespeichert = !w.stand && !w.abgeglichen_am;
	const schalter = tcp.karte({
		symbol: "spark",
		titel: __("Smart für alle Träger"),
		unter: "",
		aktion: pflegen ? tcp.knopf(w.aktiv ? __("Ausschalten") : __("Einschalten"), { aktion: "schalter", klein: true }) : "",
		inhalt: "",
	}).replace("</h2>", `</h2>`);
	const kosten = w.kostenwarnung_an ? `${Number(w.kostenwarnung || 0).toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} $` : __("Aus");
	const modell = tcp.karte({
		symbol: "sliders",
		titel: __("Modell und Grenzen"),
		aktion: stift("modell"),
		inhalt: (nieGespeichert ? tcp.hinweis(tcp.esc(__("Es ist noch nichts gespeichert. Die Felder zeigen Startwerte, die Sie anpassen können."))) : "") +
			tcp.angaben([
				{ name: __("Anbieter"), wert: w.anbieter },
				{ name: __("Standardmodell"), wert: w.modell },
				{ name: __("Region"), wert: w.region },
				{ name: __("Freigegebene Fachquellen"), wert: (w.fachquellen || "").split(/\s+/).filter(Boolean).join(", ") },
				{ name: __("Websuchen je Tag und Träger"), wert: w.websuchen_je_tag },
				{ name: __("Kostenwarnung je Tag und Träger"), wert: kosten },
			]),
	});
	const technik = tcp.karte({
		symbol: "target",
		titel: __("Beratung und Aufwand"),
		unter: nieGespeichert ? tcp.esc(__("Noch nichts gespeichert, es gilt der Startwert.")) : "",
		aktion: stift("technik"),
		inhalt: tcp.angaben([
			{ name: __("Beratung durch ein stärkeres Modell"), wert: w.berater },
			{ name: __("Aufwand beim Nachdenken"), wert: w.aufwand },
		]),
	});
	const schluessel = tcp.karte({
		symbol: "key",
		titel: __("Schlüssel"),
		unter: tcp.esc(__("Schlüssel werden nur gespeichert, nie angezeigt.")),
		inhalt: `<div class="tck-schluessel"></div>`,
	});
	const geltend = (d.fassungen || []).find((f) => f.geltend) || {};
	const entwurf = d.entwurf;
	const text = entwurf ? entwurf.text || "" : w.aktueller_text || "";
	const anweisungen = tcp.karte({
		symbol: "doc",
		titel: __("Anweisungen an Smart"),
		unter: tcp.esc(__("Es gilt Fassung {0}.", [w.aktuelle_fassung || geltend.nummer || 1])),
		inhalt: `<div class="tcp-feld tck-breit"><label class="tcp-feldname">${tcp.esc(__("Anweisungen"))}</label>
			<textarea class="tcp-feldtext tck-text" maxlength="60000"${pflegen ? "" : " readonly"}>${tcp.esc(text)}</textarea>
			<p class="tcp-feldhinweis">${tcp.esc(__("Rolle, Ton und Grundsätze. Die festen Grenzen und der Katalog der Änderungen kommen automatisch dazu."))}</p>
			<p class="tcp-feldhinweis tck-zaehler tcp-rechts">${text.length} / 60000</p></div>
			${pflegen ? `<div class="tcp-feld"><label class="tcp-feldname">${tcp.esc(__("Notiz zur Fassung"))} <span class="tcp-gedaempft">${tcp.esc(__("(optional)"))}</span></label><input type="text" class="tcp-eingabe tck-notiz" maxlength="500" value="${tcp.esc(entwurf ? entwurf.notiz || "" : "")}"></div>
			<p class="tcp-gedaempft tck-bericht-stand">${tcp.esc(entwurf && entwurf.pruefstand ? __("Bericht des Prüfstands liegt vor.") : __("Veröffentlicht wird nur mit dem Bericht eines Volllaufs des Prüfstands."))}</p>
			<div class="tcp-knoepfe"><label class="tcp-knopf tcp-klein">${tcp.symbol("upload")}<span>${tcp.esc(__("Bericht des Prüfstands wählen"))}</span><input type="file" accept="application/json,.json" class="tck-bericht" hidden></label>
			${tcp.knopf(__("Neue Fassung veröffentlichen"), { art: "haupt", aktion: "veroeffentlichen", klein: true, deaktiviert: !(entwurf && entwurf.pruefstand) })}</div>` : ""}`,
	});
	const fassungen = tcp.karte({ symbol: "clock", titel: __("Fassungen der Anweisungen"), unter: "", inhalt: `<div class="tck-fassungen"></div>` });
	s.$teil.html(schalter.replace('<div class="tcp-karte-titelblock"><h2>', `<div class="tcp-karte-titelblock tck-zeile"><h2>`).replace("</h2>", `</h2>${tcp.kapsel(w.aktiv ? __("Eingeschaltet") : __("Ausgeschaltet"), w.aktiv ? "erfolg" : "aus")}`) + modell + technik + schluessel + anweisungen + fassungen);

	tcp.tabelle(s.$teil.find(".tck-schluessel"), [
		{ id: "smart", name: __("Schlüssel für Smart"), stand: w.schluessel_hinweis, feld: "neuer_schluessel_smart" },
		{ id: "pruefstand", name: __("Schlüssel für den Prüfstand"), stand: w.pruefstand_hinweis, feld: "neuer_schluessel_pruefstand" },
	], [
		{ id: "name", titel: __("Schlüssel"), haupt: true, zelle: (z) => tcp.esc(z.name) },
		{ id: "stand", titel: __("Stand"), zelle: (z) => (z.stand && !/nicht/i.test(z.stand) ? tcp.kapsel(z.stand, "erfolg") : tcp.kapsel(__("Noch nicht hinterlegt"), "warnung")) },
	], {
		menue: (z) => (pflegen ? [{ text: __("Neuen Schlüssel eintragen"), aktion: () => tckSchluessel(s, z) }] : []),
	});

	tcp.tabelle(s.$teil.find(".tck-fassungen"), (d.fassungen || []).filter((f) => f.nummer), [
		{ id: "nummer", titel: __("Fassung"), haupt: true, zelle: (f) => tcp.esc(f.geltend ? __("Fassung {0} (gilt)", [f.nummer]) : __("Fassung {0}", [f.nummer])) },
		{ id: "datum", titel: __("Veröffentlicht"), breite: 170, zelle: (f) => (f.veroeffentlicht_am ? tcp.datum(f.veroeffentlicht_am) : f.nummer === 1 ? tcp.esc(__("Grundfassung")) : "–") },
		{ id: "notiz", titel: __("Notiz"), zelle: (f) => tcp.esc(f.notiz || "–") },
		{ id: "pruefstand", titel: __("Prüfstand"), breite: 230, zelle: (f) => tcp.esc(f.ergebnis || "–") },
	], {
		leer: __("Es gibt noch keine Fassung."),
		menue: (f) => (pflegen && !f.geltend && f.zustand === "Veröffentlicht"
			? [{ text: __("Zurück zu dieser Fassung"), aktion: () => frappe.confirm(__("Der Text der Fassung {0} wird als neue Fassung veröffentlicht und gilt ab der nächsten Nachricht.", [f.nummer]),
				() => frappe.call({ method: "tc_backoffice.plattform.zurueckfallen", args: { name: f.name }, freeze: true }).then(() => {
					frappe.show_alert({ message: __("Die frühere Fassung gilt wieder."), indicator: "green" });
					tckEinstellungen(s);
				})) }]
			: []),
	});
	s.$teil.find(".tck-fassungen").closest(".tcp-karte").find(".tcp-karte-titelblock h2").append(` <span class="tcp-zaehlmarke">${(d.fassungen || []).filter((f) => f.nummer).length}</span>`);

	const $text = s.$teil.find(".tck-text");
	$text.on("input", () => s.$teil.find(".tck-zaehler").text(`${$text.val().length} / 60000`));
	let bericht = null;
	s.$teil.find(".tck-bericht").on("change", (e) => {
		const datei = e.target.files[0];
		if (!datei) return;
		datei.text().then((inhalt) => {
			try {
				if (typeof JSON.parse(inhalt) !== "object") throw new Error();
				bericht = inhalt;
				s.$teil.find(".tck-bericht-stand").text(__("Bericht des Prüfstands gewählt: {0}", [datei.name]));
				s.$teil.find('[data-aktion="veroeffentlichen"]').prop("disabled", false);
			} catch (x) {
				frappe.msgprint(__("Dieser Bericht lässt sich nicht lesen. Bitte wählen Sie die Berichtsdatei des Prüfstands."));
			}
		});
	});
	s.$teil.find('[data-aktion="veroeffentlichen"]').on("click", () => frappe.call({
		method: TCK + "anweisung_veroeffentlichen",
		args: { text: $text.val(), notiz: s.$teil.find(".tck-notiz").val(), pruefstand: bericht },
		freeze: true,
	}).then(() => {
		frappe.show_alert({ message: __("Die neue Fassung gilt ab der nächsten Nachricht."), indicator: "green" });
		tckEinstellungen(s);
	}));

	s.$teil.find('[data-aktion="schalter"]').on("click", () => {
		if (w.aktiv) {
			frappe.confirm(`<strong>${tcp.esc(__("Smart für alle Träger ausschalten?"))}</strong><p>${tcp.esc(__("Träger nehmen dann keine neuen Nachrichten mehr an. Offene Karten lassen sich nicht mehr bestätigen, laufende Importe werden fertig."))}</p>`,
				() => tckSpeichern(s, { aktiv: 0 }, __("Smart ist ausgeschaltet.")));
		} else tckSpeichern(s, { aktiv: 1 }, __("Smart ist eingeschaltet."));
	});
	s.$teil.find('[data-aktion="modell"]').on("click", () => {
		const dlg = new frappe.ui.Dialog({
			title: __("Modell und Grenzen"),
			fields: [
				{ fieldname: "anbieter", fieldtype: "Select", label: __("Anbieter"), options: d.optionen.anbieter, default: w.anbieter },
				{ fieldname: "modell", fieldtype: "Autocomplete", label: __("Standardmodell"), default: w.modell, options: (JSON.parse(w.modelle || "[]") || []).map((m) => m.modell), description: __("Kennung des Modells beim Anbieter, zum Beispiel claude-haiku-5-5.") },
				{ fieldname: "region", fieldtype: "Data", label: __("Region"), default: w.region, description: __("Nur für AWS Bedrock, nur Regionen in der EU. Leer heißt eu-central-1 (Frankfurt).") },
				{ fieldname: "fachquellen", fieldtype: "Small Text", label: __("Freigegebene Fachquellen"), default: w.fachquellen, description: __("Eine Adresse je Zeile, zum Beispiel arbeitsagentur.de. Nur hier sucht Smart im Internet.") },
				{ fieldname: "websuchen_je_tag", fieldtype: "Int", label: __("Websuchen je Tag und Träger"), default: w.websuchen_je_tag },
				{ fieldname: "kostenwarnung_an", fieldtype: "Check", label: __("Kostenwarnung"), default: w.kostenwarnung_an },
				{ fieldname: "kostenwarnung", fieldtype: "Float", label: __("Kostenwarnung je Tag und Träger"), default: w.kostenwarnung, depends_on: "kostenwarnung_an", description: __("Ab diesem Betrag in US-Dollar erscheint eine Warnung. Smart wird dadurch nicht gesperrt.") },
			],
			primary_action_label: __("Speichern"),
			primary_action: (werte) => {
				dlg.hide();
				tckSpeichern(s, werte, __("Die Einstellungen sind gespeichert."));
			},
		});
		dlg.show();
	});
	s.$teil.find('[data-aktion="technik"]').on("click", () => {
		const dlg = new frappe.ui.Dialog({
			title: __("Beratung und Aufwand"),
			fields: [
				{ fieldname: "berater", fieldtype: "Select", label: __("Beratung durch ein stärkeres Modell"), options: d.optionen.berater, default: w.berater, description: __("Ein stärkeres Modell berät Smart bei schwierigen Fragen, höchstens zweimal je Antwort. Kostet je Antwort mehr.") },
				{ fieldname: "aufwand", fieldtype: "Select", label: __("Aufwand beim Nachdenken"), options: d.optionen.aufwand, default: w.aufwand, description: __("Wie gründlich Smart vor der Antwort nachdenkt. Höher heißt langsamer und teurer.") },
			],
			primary_action_label: __("Speichern"),
			primary_action: (werte) => {
				dlg.hide();
				tckSpeichern(s, werte, __("Beratung und Aufwand sind gespeichert."));
			},
		});
		dlg.show();
	});
}

function tckSchluessel(s, z) {
	const dlg = new frappe.ui.Dialog({
		title: __("{0} eintragen", [z.name]),
		fields: [{ fieldname: "wert", fieldtype: "Password", label: __("Neuer Schlüssel"), reqd: 1, description: __("Der bisherige Schlüssel wird ersetzt.") }],
		primary_action_label: __("Schlüssel speichern"),
		primary_action: (w) => {
			dlg.hide();
			tckSpeichern(s, { [z.feld]: w.wert }, __("Der Schlüssel ist gespeichert."));
		},
	});
	dlg.show();
}

// --- Meldungen ------------------------------------------------------------------------------

function tckMeldungen(s) {
	tcp.laden(s.$teil);
	frappe.call(TCK + "ki_meldungen").then((r) => {
		const alle = r.message || [];
		const zeichnen = () => {
			const zeilen = alle.filter((m) => s.erledigte || !m.erledigt);
			s.$teil.html(`<div class="tcp-liste tck-tabelle"></div>`);
			tcp.tabelle(s.$teil.find(".tck-tabelle"), zeilen, [
				{ id: "datum", titel: __("Gemeldet am"), breite: 170, zelle: (m) => tcp.zeitpunkt(m.erstellt_am) },
				{ id: "traeger", titel: __("Träger"), haupt: true, zelle: (m) => tcp.esc(m.traeger || m.kundennummer || "") },
				{ id: "grund", titel: __("Grund"), zelle: (m) => tcp.esc(__(TCK_GRUND[m.grund] || m.grund)) },
				{ id: "stand", titel: __("Stand"), breite: 130, zelle: (m) => (m.erledigt ? tcp.kapsel(__("Erledigt"), "erfolg") : tcp.kapsel(__("Offen"), "warten")) },
			], {
				leer: s.erledigte ? __("Es gibt keine Meldungen.") : __("Keine offenen Meldungen."),
				einheit: [__("Meldung"), __("Meldungen")],
				werkzeuge: `<label class="tcp-schalter"><input type="checkbox" class="tck-erledigte"${s.erledigte ? " checked" : ""}> ${tcp.esc(__("Auch erledigte Meldungen zeigen"))}</label>`,
				zeilenklick: (m) => tckMeldung(s, m),
				menue: (m) => [{ text: __("Ansehen"), aktion: () => tckMeldung(s, m) }],
			});
			s.$teil.find(".tck-erledigte").on("change", (e) => {
				s.erledigte = e.target.checked;
				zeichnen();
			});
		};
		zeichnen();
	}, (e) => tcp.fehler(s.$teil, e, () => tckMeldungen(s)));
}

function tckMeldung(s, m) {
	const dlg = new frappe.ui.Dialog({
		title: __("Gemeldete Antwort"),
		fields: [{
			fieldtype: "HTML",
			options: `<p class="text-muted">${tcp.esc(__("Meldung von {0} vom {1}", [m.traeger || "", tcp.zeitpunkt(m.erstellt_am)]))} · ${tcp.esc(__(TCK_GRUND[m.grund] || m.grund))}</p>
				<h5>${tcp.esc(__("Frage"))}</h5><p class="tcp-text-lang">${tcp.esc(m.frage)}</p>
				<h5>${tcp.esc(__("Antwort von Smart"))}</h5><p class="tcp-text-lang">${tcp.esc(m.antwort)}</p>
				${m.notiz ? `<h5>${tcp.esc(__("Notiz der Person"))}</h5><p>${tcp.esc(m.notiz)}</p>` : ""}`,
		}],
		primary_action_label: m.erledigt ? null : __("Als erledigt markieren"),
		primary_action: m.erledigt ? null : () => frappe.call({ method: TCK + "ki_meldung_erledigen", args: { id: m.id }, freeze: true }).then(() => {
			dlg.hide();
			frappe.show_alert({ message: __("Die Meldung ist erledigt."), indicator: "green" });
			tckMeldungen(s);
		}),
	});
	dlg.show();
}

// --- Rückmeldungen ----------------------------------------------------------------------------

function tckRueckmeldungen(s) {
	tcp.laden(s.$teil);
	frappe.call(TCK + "rueckmeldungen").then((r) => {
		const d = r.message || {};
		const alle = d.eintraege || [];
		if (!alle.length) {
			s.$teil.html(`<div class="tcp-leerstand">${tcp.symbol("doc")}<strong>${tcp.esc(__("Noch keine Rückmeldungen."))}</strong></div>`);
			return;
		}
		const f = s.filter;
		const auswahl = new Set();
		const optionen = (werte, texte) => `<option value="">${tcp.esc(__("Alle"))}</option>` + werte.map((w) => `<option value="${tcp.esc(w)}"${f[w] ? "" : ""}>${tcp.esc(__(texte ? texte[w] || w : w))}</option>`).join("");
		const bereiche = [...new Set(alle.map((x) => x.modul).filter(Boolean))];
		const filter = `<div class="tcp-filter">
			<label>${tcp.esc(__("Art"))}<select class="tcp-eingabe" data-f="art">${optionen(Object.keys(TCK_ART), TCK_ART)}</select></label>
			<label>${tcp.esc(__("Zustand"))}<select class="tcp-eingabe" data-f="zustand">${optionen(Object.keys(TCK_ZUSTAND), Object.fromEntries(Object.entries(TCK_ZUSTAND).map(([k, v]) => [k, v[0]])))}</select></label>
			<label>${tcp.esc(__("Bereich"))}<select class="tcp-eingabe" data-f="modul">${optionen(bereiche)}</select></label>
			<label>${tcp.esc(__("Von"))}<input type="date" class="tcp-eingabe" data-f="von"></label>
			<label>${tcp.esc(__("Bis"))}<input type="date" class="tcp-eingabe" data-f="bis"></label></div>`;
		s.$teil.html(filter + `<div class="tcp-liste tck-tabelle"></div>` + tcp.karte({ symbol: "users", titel: __("Gruppen ähnlicher Rückmeldungen"), inhalt: `<div class="tck-gruppen"></div>` }));
		s.$teil.find("[data-f]").each((_, el) => $(el).val(f[$(el).data("f")] || ""));
		const zeichnen = () => {
			const zeilen = alle.filter((x) => (!f.art || x.art === f.art) && (!f.zustand || x.zustand === f.zustand) && (!f.modul || x.modul === f.modul)
				&& (!f.von || x.erstellt_am.slice(0, 10) >= f.von) && (!f.bis || x.erstellt_am.slice(0, 10) <= f.bis));
			tcp.tabelle(s.$teil.find(".tck-tabelle"), zeilen, [
				{ id: "wahl", titel: "", breite: 40, zelle: (x) => `<input type="checkbox" class="tck-wahl" data-id="${tcp.esc(x.id)}"${auswahl.has(x.id) ? " checked" : ""}>` },
				{ id: "datum", titel: __("Eingang"), breite: 150, zelle: (x) => tcp.datum(x.erstellt_am) },
				{ id: "titel", titel: __("Kurztitel"), haupt: true, zelle: (x) => tcp.esc((x.angaben || {}).titel || __("Zurückgezogen, Text entfernt")) + (x.dringend ? ` ${tcp.kapsel(__("Dringend laut Meldung"), "warnung")}` : "") },
				{ id: "traeger", titel: __("Träger"), zelle: (x) => tcp.esc(x.traeger || "") },
				{ id: "art", titel: __("Art"), breite: 150, zelle: (x) => tcp.esc(__(TCK_ART[x.art] || x.art)) },
				{ id: "zustand", titel: __("Zustand"), breite: 140, zelle: (x) => tcp.kapsel(__((TCK_ZUSTAND[x.zustand] || [x.zustand])[0]), (TCK_ZUSTAND[x.zustand] || [0, "neutral"])[1]) },
				{ id: "prio", titel: __("Priorität"), breite: 100, zahl: true, zelle: (x) => tcp.esc(x.prioritaet || "–") },
			], {
				leer: __("Keine Rückmeldungen für diese Auswahl."),
				einheit: [__("Rückmeldung"), __("Rückmeldungen")],
				werkzeuge: tcp.knopf(__("Als Paket ausgeben"), { aktion: "paket", klein: true }),
				zeilenklick: (x) => tckRueckmeldung(s, x),
				menue: (x) => [
					{ text: __("Ansehen"), aktion: () => tckRueckmeldung(s, x) },
					{ text: __("Löschen"), gefahr: true, aktion: () => frappe.prompt([{ fieldname: "grund", fieldtype: "Small Text", label: __("Grund"), reqd: 1 }], (w) =>
						frappe.call({ method: TCK + "rueckmeldung_loeschen", args: { id: x.id, grund: w.grund }, freeze: true }).then(() => {
							frappe.show_alert({ message: __("Rückmeldung gelöscht."), indicator: "green" });
							tckRueckmeldungen(s);
						}), __("Rückmeldung löschen?"), __("Löschen")) },
				],
			});
		};
		zeichnen();
		tcp.tabelle(s.$teil.find(".tck-gruppen"), d.gruppen || [], [
			{ id: "titel", titel: __("Kurztitel"), haupt: true, zelle: (g) => tcp.esc(g.titel) },
			{ id: "art", titel: __("Art"), zelle: (g) => tcp.esc(__(TCK_ART[g.art] || g.art)) },
			{ id: "seite", titel: __("Seite"), zelle: (g) => tcp.esc(g.seite || __("Ohne Seite")) },
			{ id: "anzahl", titel: __("Anzahl"), zahl: true, zelle: (g) => tcp.zahl(g.anzahl) },
			{ id: "traeger", titel: __("Träger"), zahl: true, zelle: (g) => tcp.zahl(g.traeger) },
		], { einheit: [__("Gruppe"), __("Gruppen")] });
		s.$teil.on("change", "[data-f]", (e) => {
			f[$(e.currentTarget).data("f")] = $(e.currentTarget).val();
			zeichnen();
		});
		s.$teil.on("change", ".tck-wahl", (e) => {
			const id = $(e.currentTarget).data("id");
			if (e.currentTarget.checked) auswahl.add(id);
			else auswahl.delete(id);
		});
		s.$teil.on("click", '[data-aktion="paket"]', () => {
			if (!auswahl.size) {
				frappe.msgprint(__("Bitte wählen Sie 1 bis 200 Rückmeldungen."));
				return;
			}
			frappe.call({ method: TCK + "rueckmeldungen_paket", args: { ids: [...auswahl] }, freeze: true }).then((r2) => {
				const blob = new Blob([JSON.stringify(r2.message, null, 2)], { type: "application/json" });
				const link = document.createElement("a");
				link.href = URL.createObjectURL(blob);
				link.download = `rueckmeldungen-${frappe.datetime.now_date()}.json`;
				link.click();
				URL.revokeObjectURL(link.href);
				frappe.show_alert({ message: __("Paket mit {0} Rückmeldungen gespeichert.", [auswahl.size]), indicator: "green" });
			});
		});
	}, (e) => tcp.fehler(s.$teil, e, () => tckRueckmeldungen(s)));
}

function tckRueckmeldung(s, x) {
	const a = x.angaben || {};
	const angaben = [
		[__("Ziel"), a.ziel], [__("Heute"), a.heute], [__("Erwartet"), a.erwartet], [__("Schritte"), a.schritte],
		[__("Wie oft"), a.haeufigkeit], [__("Rolle"), x.rolle], [__("Anwendungsstand"), x.release], [__("Seite"), x.seite],
	].filter(([, w]) => w).map(([n, w]) => ({ name: n, wert: w }));
	const dlg = new frappe.ui.Dialog({
		title: a.titel || __("Rückmeldung"),
		size: "large",
		fields: [
			{ fieldtype: "HTML", options: `<p class="text-muted">${tcp.esc(__(TCK_ART[x.art] || x.art))} · ${tcp.esc(x.traeger || "")} · ${tcp.datum(x.erstellt_am)}${x.blockiert ? " · " + tcp.esc(__("Blockiert")) : ""}</p>${tcp.angaben(angaben)}` },
			{ fieldname: "zustand", fieldtype: "Select", label: __("Zustand"), default: x.zustand, options: Object.keys(TCK_ZUSTAND).filter((k) => k !== "ZURUECKGEZOGEN").map((k) => ({ value: k, label: __(TCK_ZUSTAND[k][0]) })) },
			{ fieldname: "ablehnungsgrund", fieldtype: "Select", label: __("Grund der Ablehnung"), depends_on: "eval:doc.zustand=='ABGELEHNT'", default: x.ablehnungsgrund, options: [""].concat(Object.keys(TCK_ABLEHNUNG).map((k) => ({ value: k, label: __(TCK_ABLEHNUNG[k]) }))) },
			{ fieldname: "was_ist_neu", fieldtype: "Data", label: __("Eintrag in „Was ist neu?“"), default: x.was_ist_neu },
			{ fieldname: "prioritaet", fieldtype: "Select", label: __("Priorität"), default: x.prioritaet ? String(x.prioritaet) : "", options: ["", "1", "2", "3", "4", "5"] },
			{ fieldname: "modul", fieldtype: "Data", label: __("Bereich"), default: x.modul },
			{ fieldname: "groesse", fieldtype: "Select", label: __("Umfang"), default: x.groesse, options: ["", { value: "klein", label: __("Klein") }, { value: "mittel", label: __("Mittel") }, { value: "gross", label: __("Groß") }] },
		],
		primary_action_label: __("Speichern"),
		primary_action: (w) => frappe.call({ method: TCK + "rueckmeldung_speichern", args: Object.assign({ id: x.id, version: x.version }, w), freeze: true }).then(() => {
			dlg.hide();
			frappe.show_alert({ message: __("Rückmeldung gespeichert."), indicator: "green" });
			tckRueckmeldungen(s);
		}, () => tckRueckmeldungen(s)),
	});
	dlg.show();
}
