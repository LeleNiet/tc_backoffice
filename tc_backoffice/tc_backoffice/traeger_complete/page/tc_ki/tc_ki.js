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
			tcp.reiter(TCK_REITER.map((r) => ({ id: r.id, text: r.text, href: `/app/tc-ki/${r.id}` })), reiter.id, __("Bereiche von KI")) +
			`<div class="tck-inhalt tcp-seite-teil"></div>`
	);
	s.$teil = s.$inhalt.find(".tck-inhalt");
	({ uebersicht: tckUebersicht, einstellungen: tckEinstellungen, meldungen: tckMeldungen, rueckmeldungen: tckRueckmeldungen })[reiter.id](s);
};

// --- Übersicht -----------------------------------------------------------------------------

function tckUebersicht(s) {
	s.$teil.off(); // erneutes Laden im selben Reiter bindet nichts doppelt
	tcp.laden(s.$teil);
	frappe.call({ method: TCK + "ki_uebersicht", silent: true }).then((r) => {
		const d = r.message || {};
		const summe = d.summe || {};
		const vor = d.vormonat || {};
		const zeilen = d.je_traeger || [];
		const verlauf = d.verlauf || [];
		const hoechst = Math.max(1, ...verlauf.map((x) => x.anfragen || 0));
		s.$teil.html(
			(d.global_aktiv ? "" : tcp.hinweis(tcp.esc(__("Smart ist für alle Träger ausgeschaltet.")), "warnung")) +
				tcp.kennzahlen([
					{ titel: __("Anfragen diesen Monat"), wert: tcp.zahl(summe.anfragen || 0), zusatz: [__("Vormonat: {0}", [tcp.zahl(vor.anfragen || 0)])] },
					{ titel: __("Kosten diesen Monat"), wert: tcp.dollar(summe.kosten_mikro_usd), zusatz: [__("Vormonat: {0}", [tcp.dollar(vor.kosten_mikro_usd)]), d.global_modell || __("Kein Modell")] },
					{ titel: __("Träger mit Nutzung"), wert: __("{0} von {1}", [d.traeger_mit_nutzung || 0, d.traeger_gesamt || 0]), zusatz: [__("Mindestens eine Anfrage im Monat")] },
					{ titel: __("Websuchen diesen Monat"), wert: tcp.zahl(summe.websuchen || 0), zusatz: [__("Nur auf freigegebenen Fachquellen")] },
				], __("Kennzahlen zu Smart")) +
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
			// Wie die Plattform: Anteil an allen Anfragen des Monats in Prozent (Antwort des Produkts)
			{ id: "anteil", titel: __("Anteil"), breite: 250, zelle: (z) => `<span class="tcp-balken" title="${tcp.esc(String(z.anteil || 0).replace(".", ","))} %"><span data-breite="${Math.min(100, Math.max(0, Number(z.anteil) || 0))}"></span></span>` },
		], {
			beschriftung: __("Nutzung je Träger"),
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
	frappe.call({ method: TCK + "ki_einstellungen", silent: true }).then((r) => tckEinstellungenZeichnen(s, r.message), (e) => tcp.fehler(s.$teil, e, () => tckEinstellungen(s)));
}

// Speichern geht als Auftrag ans Produkt. Wie in der Plattform kommt die Bestätigung erst, wenn das Produkt sie
// angenommen hat; lehnt es ab, steht sein Grund im Fenster (z. B. „Für Smart ist noch kein Schlüssel hinterlegt …“).
function tckSpeichern(s, werte, meldung) {
	return frappe.call({ method: TCK + "ki_speichern", args: { werte }, freeze: true }).then((r) => {
		tckEinstellungenZeichnen(s, r.message);
		let versuche = 0;
		const warten = () => frappe.call({ method: TCK + "ki_uebergabe" }).then((u) => {
			const stand = u.message || {};
			if (stand.uebergabe === "Wird übergeben" && versuche++ < 15) {
				setTimeout(warten, 1000);
				return;
			}
			if (stand.uebergabe === "Fehler") frappe.msgprint({ title: __("Nicht ausgeführt"), message: tcp.esc(stand.letzter_fehler), indicator: "red" });
			else if (stand.uebergabe === "Im Produkt") frappe.show_alert({ message: meldung, indicator: "green" });
			if (stand.uebergabe !== "Wird übergeben") tckEinstellungen(s);
		});
		setTimeout(warten, 500);
	});
}

// Rückfrage wie die Bestätigungsfenster der Plattform: Titel, Text, Knopf mit eigener Beschriftung
function tckFrage({ titel, text, knopf, gefahr = false, aktion }) {
	const d = new frappe.ui.Dialog({
		title: titel,
		indicator: gefahr ? "red" : null,
		fields: [{ fieldtype: "HTML", options: `<p>${tcp.esc(text)}</p>` }],
		primary_action_label: knopf,
		primary_action: () => {
			d.hide();
			aktion();
		},
	});
	if (gefahr) d.get_primary_btn().removeClass("btn-primary").addClass("btn-danger");
	d.show();
}

// Beratung und Aufwand wie die Plattform (technik-logic.ts): Wirkt die Beratung, ist die Auswahl teurer als gespeichert?
const TCK_BERATER = ["Aus", "Sonnet 5.5", "Opus 5.5"];
const TCK_AUFWAND = ["Niedrig", "Mittel", "Hoch"];
const TCK_MIT_BERATUNG = ["claude-haiku-5-5", "claude-sonnet-5-5"];
const tckBeratungWirkt = (berater, w) => berater === "Aus" || (w.anbieter === "Claude-API" && TCK_MIT_BERATUNG.includes((w.modell || "").trim()));
const tckTeurer = (neu, w) => TCK_BERATER.indexOf(neu.berater) > TCK_BERATER.indexOf(w.berater) || TCK_AUFWAND.indexOf(neu.aufwand) > TCK_AUFWAND.indexOf(w.aufwand);
const tckWirktNichtText = (w) => __("Die Beratung wirkt nur mit der Claude-API und dem Standardmodell Haiku 5.5 oder Sonnet 5.5. Mit {0} bleibt sie aus.", [w.modell]);
const tckWirktNicht = (w) => tcp.hinweis(tcp.esc(tckWirktNichtText(w)));
// Hinweis in einem Fenster von Frappe (dort gilt das Aussehen von Frappe)
const tckFensterHinweis = (text, ton) => `<div class="alert alert-${ton === "warnung" ? "warning" : "info"}">${tcp.esc(text)}</div>`;

function tckEinstellungenZeichnen(s, d) {
	const w = d.werte || {};
	const pflegen = d.darf_pflegen;
	const stift = (aktion) => (pflegen ? `<button type="button" class="tcp-knopf tcp-symbolknopf tcp-klein" data-aktion="${aktion}" aria-label="${tcp.esc(__("Bearbeiten"))}">${tcp.symbol("pencil")}</button>` : "");
	const nieGespeichert = !w.stand && !w.abgeglichen_am;
	const uebergabe = w.uebergabe === "Wird übergeben"
		? tcp.hinweis(tcp.esc(__("Wird an das Produkt übergeben …")))
		: w.uebergabe === "Fehler" && w.letzter_fehler ? tcp.hinweis(tcp.esc(w.letzter_fehler), "fehler") : "";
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
		inhalt: (w.modellwechsel ? tcp.hinweis(tcp.esc(w.modellwechsel), w.modellwechsel_teurer ? "warnung" : "info") : "") +
			(nieGespeichert ? tcp.hinweis(tcp.esc(__("Es ist noch nichts gespeichert. Die Felder zeigen Startwerte, die Sie anpassen können."))) : "") +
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
		inhalt: (tckBeratungWirkt(w.berater, w) ? "" : tckWirktNicht(w)) + tcp.angaben([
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
			<div class="tck-ergebnis"><p class="tcp-gedaempft">${tcp.esc(__("Veröffentlicht wird nur mit dem Bericht eines Volllaufs des Prüfstands."))}</p></div>
			<div class="tcp-knoepfe"><label class="tcp-knopf tcp-klein">${tcp.symbol("upload")}<span>${tcp.esc(__("Bericht des Prüfstands wählen"))}</span><input type="file" accept="application/json,.json" class="tck-bericht" hidden></label>
			${tcp.knopf(__("Neue Fassung veröffentlichen"), { art: "haupt", aktion: "veroeffentlichen", klein: true, deaktiviert: true })}</div>` : ""}`,
	});
	const fassungen = tcp.karte({ symbol: "clock", titel: __("Fassungen der Anweisungen"), unter: "", inhalt: `<div class="tck-fassungen"></div>` });
	// Ohne Gegenseite zeigt die Seite den zuletzt gelesenen Stand und sagt, warum.
	const getrennt = d.nicht_verbunden
		? tcp.hinweis(`<strong>${tcp.esc(__("Produkt nicht verbunden"))}</strong><br>${tcp.esc(d.nicht_verbunden)} ${tcp.esc(__("Angezeigt wird der zuletzt gelesene Stand."))}`, "warnung")
		: "";
	s.$teil.html(getrennt + uebergabe + schalter.replace('<div class="tcp-karte-titelblock"><h2>', `<div class="tcp-karte-titelblock tck-zeile"><h2>`).replace("</h2>", `</h2>${tcp.kapsel(w.aktiv ? __("Eingeschaltet") : __("Ausgeschaltet"), w.aktiv ? "erfolg" : "aus")}`) + modell + technik + schluessel + anweisungen + fassungen);

	tcp.tabelle(s.$teil.find(".tck-schluessel"), [
		{ id: "smart", name: __("Schlüssel für Smart"), stand: w.schluessel_hinweis, feld: "neuer_schluessel_smart" },
		{ id: "pruefstand", name: __("Schlüssel für den Prüfstand"), stand: w.pruefstand_hinweis, feld: "neuer_schluessel_pruefstand" },
	], [
		{ id: "name", titel: __("Schlüssel"), haupt: true, zelle: (z) => tcp.esc(z.name) },
		{ id: "stand", titel: __("Stand"), zelle: (z) => (tckGesetzt(z) ? tcp.kapsel(z.stand, "erfolg") : tcp.kapsel(__("Noch nicht hinterlegt"), "warnung")) },
	], {
		beschriftung: __("Schlüssel"),
		menue: (z) => (pflegen ? [
			{ text: __("Neuen Schlüssel eintragen"), aktion: () => tckSchluessel(s, z) },
			{ text: __("Verbindung testen"), deaktiviert: !tckGesetzt(z), aktion: () => tckVerbindung(z) },
		] : []),
	});

	tcp.tabelle(s.$teil.find(".tck-fassungen"), (d.fassungen || []).filter((f) => f.nummer), [
		{ id: "nummer", titel: __("Fassung"), haupt: true, zelle: (f) => tcp.esc(f.geltend ? __("Fassung {0} (gilt)", [f.nummer]) : __("Fassung {0}", [f.nummer])) },
		{ id: "datum", titel: __("Veröffentlicht"), breite: 170, zelle: (f) => (f.veroeffentlicht_am ? tcp.datum(f.veroeffentlicht_am) : f.nummer === 1 ? tcp.esc(__("Grundfassung")) : "–") },
		{ id: "notiz", titel: __("Notiz"), zelle: (f) => tcp.esc(f.notiz || "–") },
		{ id: "pruefstand", titel: __("Prüfstand"), breite: 230, zelle: (f) => tcp.esc(f.ergebnis || "–") },
	], {
		leer: __("Es gibt noch keine Fassung."),
		menue: (f) => (pflegen && !f.geltend && f.zustand === "Veröffentlicht"
			? [{ text: __("Zurück zu dieser Fassung"), aktion: () => tckFrage({
				titel: __("Auf frühere Fassung zurückgehen"),
				text: __("Der Text der Fassung {0} wird als neue Fassung veröffentlicht und gilt ab der nächsten Nachricht.", [f.nummer]),
				knopf: __("Zurückgehen"),
				aktion: () => frappe.call({ method: "tc_backoffice.plattform.zurueckfallen", args: { name: f.name }, freeze: true }).then(() => {
					frappe.show_alert({ message: __("Die frühere Fassung gilt wieder."), indicator: "green" });
					tckEinstellungen(s);
				}),
			}) }]
			: []),
	});
	s.$teil.find(".tck-fassungen").closest(".tcp-karte").find(".tcp-karte-titelblock h2").append(` <span class="tcp-zaehlmarke">${(d.fassungen || []).filter((f) => f.nummer).length}</span>`);

	const $text = s.$teil.find(".tck-text");
	const geltenderText = w.aktueller_text || "";
	let bericht = entwurf && entwurf.pruefstand ? entwurf.pruefstand : null;
	let bewertung = null;
	// Wie in der Plattform: veröffentlichen nur mit geändertem Text und bestandenem Lauf des Prüfstands
	const knopfPruefen = () => s.$teil.find('[data-aktion="veroeffentlichen"]').prop("disabled", !(bewertung && bewertung.gruen && $text.val() !== geltenderText));
	const bewerten = (inhalt) => frappe.call({ method: TCK + "pruefstand_pruefen", args: { bericht: inhalt } }).then((r) => {
		bericht = inhalt;
		bewertung = r.message;
		s.$teil.find(".tck-ergebnis").html(tckErgebnis(bewertung));
		knopfPruefen();
	}, () => {
		bericht = bewertung = null;
		knopfPruefen();
	});
	$text.on("input", () => {
		s.$teil.find(".tck-zaehler").text(`${$text.val().length} / 60000`);
		knopfPruefen();
	});
	if (pflegen && bericht) bewerten(bericht);
	s.$teil.find(".tck-bericht").on("change", (e) => {
		const datei = e.target.files[0];
		e.target.value = "";
		if (!datei) return;
		bewertung = null;
		knopfPruefen();
		if (datei.size > 2 * 1024 * 1024) {
			frappe.msgprint(__("Dieser Bericht lässt sich nicht lesen. Bitte wählen Sie die Berichtsdatei des Prüfstands."));
			return;
		}
		datei.text().then(bewerten);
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
				{ fieldname: "eu", fieldtype: "HTML" },
				{ fieldname: "anbieter", fieldtype: "Select", label: __("Anbieter"), options: d.optionen.anbieter, default: w.anbieter, onchange: () => eu() },
				{ fieldname: "modell", fieldtype: "Autocomplete", label: __("Standardmodell"), default: w.modell, options: (JSON.parse(w.modelle || "[]") || []).map((m) => m.modell), description: __("Kennung des Modells beim Anbieter, zum Beispiel claude-haiku-5-5.") },
				{ fieldname: "region", fieldtype: "Data", label: __("Region"), default: w.region, depends_on: "eval:doc.anbieter=='AWS Bedrock'", description: __("Nur für AWS Bedrock, nur Regionen in der EU. Leer heißt eu-central-1 (Frankfurt).") },
				{ fieldname: "fachquellen", fieldtype: "Small Text", label: __("Freigegebene Fachquellen"), default: w.fachquellen, description: __("Eine Adresse je Zeile, zum Beispiel arbeitsagentur.de. Nur hier sucht Smart im Internet.") },
				{ fieldname: "websuchen_je_tag", fieldtype: "Int", label: __("Websuchen je Tag und Träger"), default: w.websuchen_je_tag },
				{ fieldname: "kostenwarnung_an", fieldtype: "Check", label: __("Kostenwarnung"), default: w.kostenwarnung_an },
				{ fieldname: "kostenwarnung", fieldtype: "Float", label: __("Kostenwarnung je Tag und Träger"), default: w.kostenwarnung, depends_on: "kostenwarnung_an", description: __("Ab diesem Betrag in US-Dollar erscheint eine Warnung. Smart wird dadurch nicht gesperrt.") },
			],
			primary_action_label: __("Speichern"),
			primary_action: (werte) => {
				dlg.hide();
				delete werte.eu;
				tckSpeichern(s, werte, __("Die Einstellungen sind gespeichert."));
			},
		});
		// Wie in der Plattform: Warnung beim Wechsel von AWS Bedrock (feste EU-Region) zur Claude-API
		const eu = () => dlg.fields_dict.eu.$wrapper.html(w.anbieter === "AWS Bedrock" && dlg.get_value("anbieter") === "Claude-API"
			? tckFensterHinweis(__("Mit der Claude-API verarbeitet der Anbieter die Anfragen nicht mehr fest in einer Region der EU. Bitte prüfen Sie vorher Auftragsverarbeitung und Datenschutzhinweise der Träger."), "warnung") : "");
		dlg.show();
		eu();
	});
	s.$teil.find('[data-aktion="technik"]').on("click", () => {
		// Aufwand wie in der Plattform: niedrig und mittel; „Hoch“ nur, wenn es schon gilt
		const aufwand = TCK_AUFWAND.filter((a) => a !== "Hoch" || w.aufwand === "Hoch");
		const dlg = new frappe.ui.Dialog({
			title: __("Beratung und Aufwand"),
			fields: [
				{ fieldname: "hinweise", fieldtype: "HTML" },
				{ fieldname: "berater", fieldtype: "Select", label: __("Beratung durch ein stärkeres Modell"), options: d.optionen.berater, default: w.berater, description: __("Ein stärkeres Modell berät Smart bei schwierigen Fragen, höchstens zweimal je Antwort. Kostet je Antwort mehr."), onchange: () => hinweise() },
				{ fieldname: "aufwand", fieldtype: "Select", label: __("Aufwand beim Nachdenken"), options: aufwand, default: w.aufwand, description: __("Wie gründlich Smart vor der Antwort nachdenkt. Höher heißt langsamer und teurer."), onchange: () => hinweise() },
			],
			primary_action_label: __("Speichern"),
			primary_action: (werte) => {
				dlg.hide();
				tckSpeichern(s, { berater: werte.berater, aufwand: werte.aufwand }, __("Beratung und Aufwand sind gespeichert."));
			},
		});
		const hinweise = () => {
			const neu = { berater: dlg.get_value("berater") || w.berater, aufwand: dlg.get_value("aufwand") || w.aufwand };
			dlg.fields_dict.hinweise.$wrapper.html(
				(tckTeurer(neu, w) ? tckFensterHinweis(__("Diese Auswahl macht jede Antwort bei allen Trägern teurer. Bitte prüfen Sie nach dem Speichern die Kosten in der Übersicht."), "warnung") : "") +
					(tckBeratungWirkt(neu.berater, w) ? "" : tckFensterHinweis(tckWirktNichtText(w)))
			);
		};
		dlg.show();
		hinweise();
	});
}

const tckGesetzt = (z) => Boolean(z.stand) && z.stand !== __("Noch nicht hinterlegt");

// „Verbindung testen“ wie in der Plattform: Das Produkt prüft den hinterlegten Schlüssel, geändert wird nichts
function tckVerbindung(z) {
	frappe.call({ method: "tc_backoffice.plattform.verbindung_testen", args: { art: z.id }, freeze: true, freeze_message: __("Verbindung wird geprüft …") }).then((r) => {
		const e = r.message || {};
		frappe.show_alert({ message: tcp.esc(e.meldung || ""), indicator: e.ok ? "green" : "red" }, 8);
	});
}

// Ergebnis des Prüfstands wie in der Plattform: Hinweis mit Zahl der Fälle, je Prüfung Ergebnis, Ziel und Stand
function tckErgebnis(e) {
	const zeilen = (e.pruefungen || []).map((p) => `<tr><td class="tcp-haupt">${tcp.esc(p.pruefung)}</td><td class="tcp-zahl">${tcp.esc(p.ist)}</td><td class="tcp-zahl">${tcp.esc(p.soll)}</td><td>${tcp.kapsel(p.erfuellt ? __("Erreicht") : __("Verfehlt"), p.erfuellt ? "erfolg" : "fehler")}</td></tr>`).join("");
	return tcp.hinweis(tcp.esc(e.text), e.gruen ? "erfolg" : "warnung") +
		`<div class="tcp-tabelle-rahmen"><table class="tcp-tabelle" aria-label="${tcp.esc(__("Ergebnis des Prüfstands"))}"><thead><tr><th>${tcp.esc(__("Prüfung"))}</th><th class="tcp-zahl">${tcp.esc(__("Ergebnis"))}</th><th class="tcp-zahl">${tcp.esc(__("Ziel"))}</th><th>${tcp.esc(__("Stand"))}</th></tr></thead><tbody>${zeilen}</tbody></table></div>`;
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
	frappe.call({ method: TCK + "ki_meldungen", silent: true }).then((r) => {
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
// Wie die Plattform (KiRueckmeldungen.tsx): Liste mit Suche und Filtern, Fenster zum Bearbeiten, Löschen nach Bestätigung,
// Gruppen ähnlicher Rückmeldungen; „Als Paket ausgeben“ für die Auswahl aus beiden Listen.

const TCK_NACH = {
	NEU: ["NEU", "ANGENOMMEN", "ERLEDIGT", "ABGELEHNT"], ANGENOMMEN: ["ANGENOMMEN", "ERLEDIGT", "ABGELEHNT"], ERLEDIGT: ["ERLEDIGT", "ANGENOMMEN"],
	ABGELEHNT: ["ABGELEHNT", "ANGENOMMEN"], ZURUECKGEZOGEN: ["ZURUECKGEZOGEN"],
};
const TCK_HAEUFIGKEIT = { taeglich: "Täglich", woechentlich: "Wöchentlich", selten: "Selten" };
const TCK_GROESSE = { klein: "Klein", mittel: "Mittel", gross: "Groß" };
const tckTitel = (titel) => titel || __("Zurückgezogen, Text entfernt");

function tckRueckmeldungen(s) {
	s.$teil.off(); // erneutes Laden im selben Reiter bindet nichts doppelt
	tcp.laden(s.$teil);
	frappe.call({ method: TCK + "rueckmeldungen", silent: true }).then((r) => {
		const d = r.message || {};
		const alle = d.eintraege || [];
		const darf = d.darf_pflegen;
		const f = s.filter;
		const auswahl = new Set();
		const optionen = (werte, texte) => `<option value="">${tcp.esc(__("Alle"))}</option>` + werte.map((w) => `<option value="${tcp.esc(w)}">${tcp.esc(__(texte ? texte[w] || w : w))}</option>`).join("");
		const bereiche = [...new Set(alle.map((x) => x.modul).filter(Boolean))].sort();
		const filter = `<div class="tcp-filter">
			<label>${tcp.esc(__("Art"))}<select class="tcp-eingabe" data-f="art">${optionen(Object.keys(TCK_ART), TCK_ART)}</select></label>
			<label>${tcp.esc(__("Zustand"))}<select class="tcp-eingabe" data-f="zustand">${optionen(Object.keys(TCK_ZUSTAND), Object.fromEntries(Object.entries(TCK_ZUSTAND).map(([k, v]) => [k, v[0]])))}</select></label>
			<label>${tcp.esc(__("Bereich"))}<select class="tcp-eingabe" data-f="modul">${optionen(bereiche)}</select></label>
			<label>${tcp.esc(__("Von"))}<input type="date" class="tcp-eingabe" data-f="von"></label>
			<label>${tcp.esc(__("Bis"))}<input type="date" class="tcp-eingabe" data-f="bis"></label>
			<button type="button" class="tcp-knopf tcp-klein tck-filter-weg" hidden>${tcp.esc(__("Filter zurücksetzen"))}</button></div>`;
		const gruppenKarte = (d.gruppen || []).length
			? tcp.karte({ symbol: "board", titel: __("Gruppen ähnlicher Rückmeldungen"), unter: "", inhalt: `<div class="tck-gruppen"></div>` })
			: "";
		s.$teil.html(filter + `<div class="tcp-liste tck-tabelle"></div>` + gruppenKarte);
		s.$teil.find("[data-f]").each((_, el) => $(el).val(f[$(el).data("f")] || ""));
		const paketKnopf = darf ? tcp.knopf(__("Als Paket ausgeben"), { aktion: "paket", klein: true }) : "";
		const wahl = (ids) => `<input type="checkbox" class="tck-wahl" aria-label="${tcp.esc(__("Auswählen"))}" data-ids="${tcp.esc(ids.join(","))}"${ids.length && ids.every((i) => auswahl.has(i)) ? " checked" : ""}>`;
		const zeichnen = () => {
			const aktiv = ["art", "zustand", "modul", "von", "bis"].filter((k) => f[k]).length;
			s.$teil.find(".tck-filter-weg").prop("hidden", !aktiv);
			const zeilen = alle.filter((x) => (!f.art || x.art === f.art) && (!f.zustand || x.zustand === f.zustand) && (!f.modul || x.modul === f.modul)
				&& (!f.von || x.erstellt_am.slice(0, 10) >= f.von) && (!f.bis || x.erstellt_am.slice(0, 10) <= f.bis));
			tcp.tabelle(s.$teil.find(".tck-tabelle"), zeilen, [
				...(darf ? [{ id: "wahl", titel: "", breite: 40, zelle: (x) => wahl([x.id]) }] : []),
				{ id: "datum", titel: __("Eingang"), breite: 160, zelle: (x) => tcp.zeitpunkt(x.erstellt_am) },
				{ id: "titel", titel: __("Kurztitel"), haupt: true, zelle: (x) => tcp.esc(tckTitel((x.angaben || {}).titel))
					+ (x.dringend ? ` ${tcp.kapsel(__("Dringend laut Meldung"), "fehler")}` : "") + (x.unklar ? ` ${tcp.kapsel(__("Unklar"), "neutral")}` : "") },
				{ id: "traeger", titel: __("Träger"), breite: 200, zelle: (x) => tcp.esc(x.traeger || "–") },
				{ id: "art", titel: __("Art"), breite: 170, zelle: (x) => tcp.esc(__(TCK_ART[x.art] || x.art)) },
				{ id: "zustand", titel: __("Zustand"), breite: 140, zelle: (x) => tcp.kapsel(__((TCK_ZUSTAND[x.zustand] || [x.zustand])[0]), (TCK_ZUSTAND[x.zustand] || [0, "neutral"])[1]) },
				{ id: "prio", titel: __("Priorität"), breite: 100, zahl: true, zelle: (x) => tcp.esc(x.prioritaet || "–") },
			], {
				beschriftung: __("Rückmeldungen"),
				suche: (x, q) => `${tckTitel((x.angaben || {}).titel)} ${x.traeger || ""} ${x.seite || ""}`.toLocaleLowerCase("de").includes(q),
				leer: aktiv ? __("Keine Rückmeldungen für diese Auswahl.") : __("Noch keine Rückmeldungen."),
				einheit: [__("Rückmeldung"), __("Rückmeldungen")],
				werkzeuge: paketKnopf,
				zeilenklick: (x) => tckRueckmeldung(s, x, d),
				menue: (x) => [
					{ text: __("Ansehen"), aktion: () => tckRueckmeldung(s, x, d) },
					...(darf ? [{ text: __("Löschen"), gefahr: true, aktion: () => tckRueckmeldungLoeschen(s, x) }] : []),
				],
			});
		};
		zeichnen();
		if ((d.gruppen || []).length) {
			const idsDer = (g) => alle.filter((x) => x.gruppe === g.nr).map((x) => x.id);
			tcp.tabelle(s.$teil.find(".tck-gruppen"), d.gruppen, [
				...(darf ? [{ id: "wahl", titel: "", breite: 40, zelle: (g) => wahl(idsDer(g)) }] : []),
				{ id: "titel", titel: __("Kurztitel"), haupt: true, zelle: (g) => tcp.esc(tckTitel(g.titel)) + (g.dringend ? ` ${tcp.kapsel(__("Dringend laut Meldung"), "fehler")}` : "") },
				{ id: "art", titel: __("Art"), breite: 170, zelle: (g) => tcp.esc(__(TCK_ART[g.art] || g.art)) },
				{ id: "seite", titel: __("Seite"), breite: 200, zelle: (g) => tcp.esc(g.seite || __("Ohne Seite")) },
				{ id: "anzahl", titel: __("Anzahl"), zahl: true, breite: 100, zelle: (g) => tcp.zahl(g.anzahl) },
				{ id: "traeger", titel: __("Träger"), zahl: true, breite: 100, zelle: (g) => tcp.zahl(g.traeger) },
			], { beschriftung: __("Gruppen ähnlicher Rückmeldungen"), einheit: [__("Gruppe"), __("Gruppen")], werkzeuge: paketKnopf });
		}
		s.$teil.on("change", "[data-f]", (e) => {
			f[$(e.currentTarget).data("f")] = $(e.currentTarget).val();
			zeichnen();
		});
		s.$teil.on("click", ".tck-filter-weg", () => {
			["art", "zustand", "modul", "von", "bis"].forEach((k) => delete f[k]);
			s.$teil.find("[data-f]").val("");
			zeichnen();
		});
		s.$teil.on("change", ".tck-wahl", (e) => {
			const ids = String($(e.currentTarget).data("ids") || "").split(",").filter(Boolean);
			ids.forEach((i) => (e.currentTarget.checked ? auswahl.add(i) : auswahl.delete(i)));
		});
		s.$teil.on("click", '[data-aktion="paket"]', () => {
			if (!auswahl.size || auswahl.size > 200) {
				frappe.msgprint(__("Bitte wählen Sie 1 bis 200 Rückmeldungen."));
				return;
			}
			frappe.call({ method: TCK + "rueckmeldungen_paket", args: { ids: [...auswahl] }, freeze: true }).then((r2) => {
				const p = r2.message || {};
				const link = document.createElement("a");
				link.href = URL.createObjectURL(new Blob([p.markdown || ""], { type: "text/markdown;charset=utf-8" }));
				link.download = `${p.dateiname || "rueckmeldungen"}.md`;
				link.click();
				URL.revokeObjectURL(link.href);
				frappe.show_alert({ message: __("Paket mit {0} Rückmeldungen gespeichert.", [p.anzahl]), indicator: "green" });
				auswahl.clear();
				s.$teil.find(".tck-wahl").prop("checked", false);
			});
		});
	}, (e) => tcp.fehler(s.$teil, e, () => tckRueckmeldungen(s)));
}

function tckRueckmeldungLoeschen(s, x, danach) {
	tckFrage({
		titel: __("Rückmeldung löschen?"),
		text: __("Die Rückmeldung wird endgültig gelöscht. Im Protokoll bleiben nur Art und Zustand."),
		knopf: __("Löschen"),
		gefahr: true,
		aktion: () => frappe.call({ method: TCK + "rueckmeldung_loeschen", args: { id: x.id, version: x.version }, freeze: true }).then(() => {
			if (danach) danach();
			frappe.show_alert({ message: __("Rückmeldung gelöscht."), indicator: "green" });
			tckRueckmeldungen(s);
		}, () => tckRueckmeldungen(s)),
	});
}

function tckRueckmeldung(s, x, d) {
	const a = x.angaben || {};
	const darf = d.darf_pflegen;
	const aenderbar = darf && x.zustand !== "ZURUECKGEZOGEN";
	const liste = (w) => (w && w.length ? w.join(", ") : "–");
	const angaben = [
		{ name: __("Kurztitel"), wert: tckTitel(a.titel) },
		{ name: __("Träger"), wert: x.traeger || "–" },
		{ name: __("Eingang"), wert: tcp.zeitpunkt(x.erstellt_am) },
		{ name: __("Art"), wert: __(TCK_ART[x.art] || x.art) },
		{ name: __("Ziel"), wert: a.ziel || "–" },
		{ name: __("Heute"), wert: a.heute || "–" },
		{ name: __("Erwartet"), wert: a.erwartet || "–" },
		a.schritte ? { name: __("Schritte"), wert: a.schritte } : null,
		{ name: __("Wie oft"), wert: a.haeufigkeit ? __(TCK_HAEUFIGKEIT[a.haeufigkeit] || a.haeufigkeit) : "–" },
		x.blockiert ? { name: __("Blockiert"), wert: __("Blockiert") } : null,
		{ name: __("Seite"), wert: x.seite || __("Ohne Seite") },
		{ name: __("Rolle"), wert: x.rolle || "–" },
		{ name: __("Anwendungsstand"), wert: x.release || "–" },
		{ name: __("Fehlercodes"), wert: liste(x.fehlercodes) },
		{ name: __("Werkzeuge"), wert: liste(x.werkzeuge) },
	];
	const felder = [{ fieldtype: "HTML", options: tcp.angaben(angaben) }];
	if (aenderbar) {
		felder.push(
			{ fieldname: "zustand", fieldtype: "Select", label: __("Zustand"), default: x.zustand, options: TCK_NACH[x.zustand].map((k) => ({ value: k, label: __(TCK_ZUSTAND[k][0]) })) },
			{ fieldname: "ablehnungsgrund", fieldtype: "Select", label: __("Grund der Ablehnung"), depends_on: "eval:doc.zustand=='ABGELEHNT'", mandatory_depends_on: "eval:doc.zustand=='ABGELEHNT'", default: x.ablehnungsgrund, options: [""].concat(Object.keys(TCK_ABLEHNUNG).map((k) => ({ value: k, label: __(TCK_ABLEHNUNG[k]) }))) },
			...((d.neuigkeiten || []).length || x.was_ist_neu
				? [{ fieldname: "was_ist_neu", fieldtype: "Select", label: __("Eintrag in „Was ist neu?“"), depends_on: "eval:doc.zustand=='ERLEDIGT'", default: x.was_ist_neu || "",
					options: [{ value: "", label: __("Kein Eintrag") }].concat((d.neuigkeiten || []).map((n) => ({ value: n.name, label: n.titel || n.name }))) }]
				: []),
			{ fieldname: "prioritaet", fieldtype: "Select", label: __("Priorität"), default: x.prioritaet ? String(x.prioritaet) : "", options: ["", "1", "2", "3"] },
			{ fieldname: "modul", fieldtype: "Data", label: __("Bereich"), default: x.modul, length: 40 },
			{ fieldname: "groesse", fieldtype: "Select", label: __("Umfang"), default: x.groesse || "", options: [""].concat(Object.keys(TCK_GROESSE).map((k) => ({ value: k, label: __(TCK_GROESSE[k]) }))) },
		);
	}
	const dlg = new frappe.ui.Dialog({
		title: __("Rückmeldung"),
		size: "large",
		fields: felder,
		primary_action_label: aenderbar ? __("Speichern") : null,
		primary_action: aenderbar
			? (w) => frappe.call({ method: TCK + "rueckmeldung_speichern", args: Object.assign({ id: x.id, version: x.version }, w), freeze: true }).then(() => {
				dlg.hide();
				frappe.show_alert({ message: __("Rückmeldung gespeichert."), indicator: "green" });
				tckRueckmeldungen(s);
			}, () => tckRueckmeldungen(s))
			: null,
		secondary_action_label: darf ? __("Löschen") : null,
		secondary_action: darf ? () => tckRueckmeldungLoeschen(s, x, () => dlg.hide()) : null,
	});
	dlg.show();
	if (darf) dlg.get_secondary_btn().addClass("btn-danger");
}
