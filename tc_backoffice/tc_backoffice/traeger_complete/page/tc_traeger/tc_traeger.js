// Seite „Träger“ wie in der Plattform (/plattform/mandanten): Liste mit Kennzahlkacheln als Filter, Suche,
// „Nur gesperrte“ und Tabelle; mit /app/tc-traeger/<Kundennummer> die Trägerakte mit allen Karten in der
// Reihenfolge der Plattform. Daten und Rechte liefert der Server (tc_backoffice.traeger).
const TCT = "tc_backoffice.traeger.";

const TCT_ZUSTAND = {
	aktiv: ["Aktiv", "erfolg"],
	test: ["Testträger", "warten"],
	gesperrt: ["Gesperrt", "fehler"],
	nur_lesen: ["Nur lesen", "warnung"],
};
const TCT_EINRICHTUNG = { eingeladen: ["Eingeladen", "warten"], laeuft: ["In Einrichtung", "info"], abgeschlossen: ["In Betrieb", "erfolg"] };
const TCT_PAKET = { basic: "Basic", premium: "Premium", ultra: "Ultra" };
const TCT_WEG = { manuell: "Wir richten selbst ein", azav_pilot: "Daten spielen wir ein (AZAV Pilot)" };
const TCT_ART = {
	notfallweg: "Notfallweg",
	zugang_zuruecksetzen: "Zugang zurücksetzen",
	einrichtung_zuruecksetzen: "Einrichtung zurücksetzen",
	loeschen: "Träger löschen",
};
const TCT_UEBERNAHME = {
	UNAVAILABLE: ["folgt", "aus"],
	OPEN: ["Offen", "aus"],
	DRY_RUN_ERRORS: ["Probelauf mit Fehlern", "fehler"],
	DRY_RUN_READY: ["Probelauf ohne Fehler", "info"],
	APPLIED: ["angewendet", "erfolg"],
	REVERTED: ["zurückgenommen", "warnung"],
};

frappe.pages["tc-traeger"].on_page_load = function (wrapper) {
	const { $inhalt } = tcp.seite(wrapper, __("Träger"));
	wrapper.tct = { $inhalt, filter: "alle", gesperrt: false };
};

frappe.pages["tc-traeger"].on_page_show = function (wrapper) {
	const kn = frappe.get_route()[1];
	if (kn) tctAkte(wrapper.tct, decodeURIComponent(kn));
	else tctListe(wrapper.tct);
};

// --- Liste ---------------------------------------------------------------------------------

function tctListe(s) {
	const { $inhalt } = s;
	tcp.laden($inhalt);
	frappe.call(TCT + "liste").then((r) => {
		const d = r.message;
		const zeichnen = () => {
			const z = d.zeilen;
			const anzahl = (f) => z.filter(f).length;
			const oderLeer = (n) => (n ? n : null);
			const kacheln = [
				{ titel: __("Träger"), wert: z.length, symbol: "building", ton: "info", filter: "alle", gedrueckt: s.filter === "alle" },
				{ titel: __("In Betrieb"), wert: oderLeer(anzahl((x) => x.einrichtung_stand === "abgeschlossen")), symbol: "check-circle", ton: "erfolg", filter: "betrieb", gedrueckt: s.filter === "betrieb" },
				{ titel: __("In Einrichtung"), wert: oderLeer(anzahl((x) => x.einrichtung_stand === "laeuft")), symbol: "gear", ton: "info", filter: "einrichtung", gedrueckt: s.filter === "einrichtung" },
				{ titel: __("Testträger"), wert: oderLeer(anzahl((x) => x.zustand === "test")), symbol: "monitor", ton: "info", filter: "test", gedrueckt: s.filter === "test" },
			];
			const anlegen = d.darf_anlegen || d.darf_handeln ? tcp.knopf(__("Träger anlegen"), { art: "haupt", symbol: "plus", aktion: "anlegen" }) : "";
			$inhalt.html(
				tcp.kopf({ symbol: "building", titel: __("Träger"), beschreibung: tcp.esc(__("Alle Träger auf der Plattform mit Zustand, Paket und Stand der Einrichtung.")), aktionen: anlegen }) +
					tcp.kennzahlen(kacheln) +
					`<div class="tcp-flaeche"><div class="tcp-liste"></div></div>`
			);
			const passt = {
				alle: () => true,
				betrieb: (x) => x.einrichtung_stand === "abgeschlossen",
				einrichtung: (x) => x.einrichtung_stand === "laeuft",
				test: (x) => x.zustand === "test",
			}[s.filter];
			const zeilen = z.filter((x) => passt(x) && (!s.gesperrt || x.zustand === "gesperrt"));
			tcp.tabelle($inhalt.find(".tcp-liste"), zeilen, [
				{ id: "traeger", titel: __("Träger"), haupt: true, zelle: (x) => tcp.esc(x.traeger) },
				{ id: "zustand", titel: __("Zustand"), breite: 140, zelle: (x) => tctZustand(x) },
				{ id: "paket", titel: __("Paket"), breite: 130, zelle: (x) => tcp.esc(TCT_PAKET[x.paket] || "—") },
				{ id: "einrichtung", titel: __("Einrichtung"), zelle: (x) => (TCT_EINRICHTUNG[x.einrichtung_stand] ? tcp.kapsel(...TCT_EINRICHTUNG[x.einrichtung_stand]) : "") },
				{ id: "angelegt", titel: __("Angelegt am"), breite: 140, zelle: (x) => tcp.datum(x.creation) },
			], {
				suche: (x, q) => `${x.traeger} ${x.kurzname || ""} ${x.name}`.toLocaleLowerCase("de").includes(q),
				suchtext: __("Name oder Kurzname"),
				leer: __("Noch keine Träger vorhanden."),
				einheit: [__("Eintrag"), __("Einträge")],
				werkzeuge: `<label class="tcp-schalter"><input type="checkbox" class="tct-gesperrt"${s.gesperrt ? " checked" : ""}> ${tcp.esc(__("Nur gesperrte"))}</label>`,
				zeilenklick: (x) => frappe.set_route("tc-traeger", x.name),
				menue: (x) => [
					{ text: __("Trägerakte öffnen"), aktion: () => frappe.set_route("tc-traeger", x.name) },
					x.kunde ? { text: __("Kunde im ERP öffnen"), aktion: () => frappe.set_route("Form", "Customer", x.kunde) } : null,
				].filter(Boolean),
			});
			$inhalt.find("[data-filter]").on("click", (e) => {
				s.filter = $(e.currentTarget).data("filter");
				zeichnen();
			});
			$inhalt.find(".tct-gesperrt").on("change", (e) => {
				s.gesperrt = e.target.checked;
				zeichnen();
			});
			$inhalt.find('[data-aktion="anlegen"]').on("click", () => tctAnlegen(s, d));
		};
		zeichnen();
	}, (e) => tcp.fehler($inhalt, e, () => tctListe(s)));
}

function tctZustand(x) {
	const [text, ton] = TCT_ZUSTAND[x.zustand] || [x.zustand || "—", "neutral"];
	return tcp.kapsel(__(text), ton);
}

// Fenster „Träger anlegen“ wie in der Plattform: fünf Schritte Träger, Anschrift, Rechtliches, Paket und Weg,
// verwaltende Person. Testträger legt das Fenster direkt an (Hinweisband, keine E-Mails). Echte Träger entstehen
// im Backoffice mit dem Vertrag im CRM („Gewonnen“), damit Kunde, Abo und Rechnung passen; das Fenster führt dorthin.
const TCT_SCHRITTE = [
	["traeger", "Träger", ["name", "kurzname", "zeitzone", "art", "echt_hinweis"]],
	["anschrift", "Anschrift", ["strasse", "plz", "ort", "email", "telefon"]],
	["rechtliches", "Rechtliches", ["rechtliches_text", "rechtsform", "vertretung", "registergericht", "registernummer"]],
	["paket", "Paket und Weg", ["paket", "paket_ab", "weg"]],
	["person", "Verwaltende Person", ["person_text", "gf_vorname", "gf_nachname", "gf_email", "danach"]],
];
const TCT_PFLICHT = {
	traeger: ["name", "kurzname", "art"], anschrift: ["strasse", "plz", "ort", "email"], rechtliches: [],
	paket: ["paket", "paket_ab", "weg"], person: ["gf_vorname", "gf_nachname", "gf_email"],
};
const TCT_RECHTSFORMEN = ["GmbH", "gGmbH", "e. V.", "UG (haftungsbeschränkt)", "GmbH & Co. KG", "Einzelunternehmen", "Andere"];

// Inhalt eines Frappe-Fensters mit den Farben der Plattform (die Variablen hängen an .tcp-wrapper).
function tctFenster(html) {
	return `<div class="tcp-wrapper">${html}</div>`;
}

function tctKurzname(name) {
	return (name || "").trim().toLowerCase().replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss")
		.normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-+/, "").slice(0, 40).replace(/-+$/, "");
}

function tctAnlegen(s, liste) {
	const heute = frappe.datetime.get_today();
	const zonen = typeof Intl.supportedValuesOf === "function" ? Intl.supportedValuesOf("timeZone") : [];
	let schritt = 0;
	let eigenerKurzname = false;
	let gleicherNameOk = null;
	const dlg = new frappe.ui.Dialog({
		title: __("Träger anlegen"),
		size: "large",
		fields: [
			{ fieldname: "schritte", fieldtype: "HTML" },
			{ fieldname: "name", fieldtype: "Data", label: __("Name"), description: __("So wie im Register, zum Beispiel „Lernhafen Süd gGmbH“."),
				onchange: () => { if (!eigenerKurzname) dlg.set_value("kurzname", tctKurzname(dlg.get_value("name"))); } },
			{ fieldname: "kurzname", fieldtype: "Data", label: __("Kurzname"), description: __("3 bis 40 Zeichen: Kleinbuchstaben, Ziffern und Bindestrich. Für die Anmeldung; bleibt fest."),
				onchange: () => { if (dlg.get_value("kurzname") !== tctKurzname(dlg.get_value("name"))) eigenerKurzname = true; } },
			{ fieldname: "zeitzone", fieldtype: "Autocomplete", label: __("Zeitzone"), options: zonen.includes("Europe/Berlin") ? zonen : ["Europe/Berlin"].concat(zonen), default: "Europe/Berlin" },
			{ fieldname: "art", fieldtype: "Select", label: __("Art des Trägers"), options: [{ value: "", label: __("Bitte wählen") }, { value: "echt", label: __("Echter Träger") }, { value: "test", label: __("Testträger (Hinweisband, keine E-Mails)") }],
				onchange: () => zeigen() },
			{ fieldname: "echt_hinweis", fieldtype: "HTML", options: tctFenster(tcp.hinweis(tcp.esc(__("Echte Träger entstehen im Backoffice mit dem Vertrag: Legen Sie im CRM einen Deal mit Anschrift und rechtlichen Angaben an. Mit „Gewonnen“ entstehen Kunde, Abo und der Träger auf der Plattform mit der Einladung an die verwaltende Person.")), "info")) },
			{ fieldname: "strasse", fieldtype: "Data", label: __("Straße und Hausnummer") },
			{ fieldname: "plz", fieldtype: "Data", label: __("PLZ") },
			{ fieldname: "ort", fieldtype: "Data", label: __("Ort") },
			{ fieldname: "email", fieldtype: "Data", options: "Email", label: __("E-Mail-Adresse des Trägers") },
			{ fieldname: "telefon", fieldtype: "Data", options: "Phone", label: __("Telefon") },
			{ fieldname: "rechtliches_text", fieldtype: "HTML", options: `<p class="tcp-gedaempft">${tcp.esc(__("Für Rechnungen und das Impressum des Trägers. Fehlendes ergänzt der Träger später unter Stammdaten."))}</p>` },
			{ fieldname: "rechtsform", fieldtype: "Select", label: __("Rechtsform"), options: [""].concat(TCT_RECHTSFORMEN) },
			{ fieldname: "vertretung", fieldtype: "Data", label: __("Vertretungsberechtigt") },
			{ fieldname: "registergericht", fieldtype: "Data", label: __("Registergericht") },
			{ fieldname: "registernummer", fieldtype: "Data", label: __("Registernummer") },
			{ fieldname: "paket", fieldtype: "Select", label: __("Paket"), options: [{ value: "", label: __("Bitte wählen") }].concat(Object.entries(TCT_PAKET).map(([value, label]) => ({ value, label }))) },
			{ fieldname: "paket_ab", fieldtype: "Select", label: __("Paket gilt ab"), description: __("Die erste Zuordnung geht an jedem Tag."), options: [{ value: heute, label: __("Heute, {0}", [frappe.datetime.str_to_user(heute)]) }], default: heute },
			{ fieldname: "weg", fieldtype: "Select", label: __("Weg der Einrichtung"), description: __("Beim Wechsel übernimmt der Träger seine Daten aus AZAV Pilot; sonst richtet er alles selbst ein."),
				options: [{ value: "", label: __("Bitte wählen") }, { value: "azav_pilot", label: __("Wechsel von AZAV Pilot") }, { value: "manuell", label: __("Manuell einrichten") }] },
			{ fieldname: "person_text", fieldtype: "HTML", options: `<p class="tcp-gedaempft">${tcp.esc(__("Diese Person verwaltet den Träger zuerst und lädt weitere ein. Sie erhält die Einladung zur Einrichtung."))}</p>` },
			{ fieldname: "gf_vorname", fieldtype: "Data", label: __("Vorname") },
			{ fieldname: "gf_nachname", fieldtype: "Data", label: __("Nachname") },
			{ fieldname: "gf_email", fieldtype: "Data", options: "Email", label: __("E-Mail-Adresse") },
			{ fieldname: "danach", fieldtype: "Select", label: __("Danach"), options: [{ value: "invite", label: __("Einladung erfassen (Testträger: kein Versand)") }], default: "invite" },
		],
		secondary_action_label: __("Zurück"),
		secondary_action: () => { if (schritt > 0) { schritt -= 1; zeigen(); } },
		primary_action: () => weiter(),
	});
	const pflicht = new Set(Object.values(TCT_PFLICHT).flat());
	const zeigen = () => {
		const [id] = TCT_SCHRITTE[schritt];
		const echt = id === "traeger" && dlg.get_value("art") === "echt";
		TCT_SCHRITTE.forEach(([sid, , felder]) => felder.forEach((f) => {
			// Nur ändern, was sich ändert: set_df_property zeichnet das Feld neu und verwirft sonst eine Eingabe,
			// die Frappe noch nicht übernommen hat.
			const sichtbar = sid === id && (f !== "echt_hinweis" || echt);
			const df = dlg.fields_dict[f].df;
			if (!!df.hidden === sichtbar) dlg.set_df_property(f, "hidden", sichtbar ? 0 : 1);
			if (pflicht.has(f) && !!df.reqd !== sichtbar) dlg.set_df_property(f, "reqd", sichtbar ? 1 : 0);
		}));
		dlg.fields_dict.schritte.$wrapper.html(`<ol class="tcp-schrittfolge">${TCT_SCHRITTE.map(([, titel], i) =>
			`<li class="${i === schritt ? "tcp-aktuell" : i < schritt ? "tcp-erledigt" : ""}"><span>${i + 1}</span>${tcp.esc(__(titel))}</li>`).join("")}</ol>`);
		const letzter = schritt === TCT_SCHRITTE.length - 1;
		dlg.set_primary_action(echt ? __("Deal im CRM anlegen") : letzter ? __("Träger anlegen") : __("Weiter"), () => weiter());
		dlg.get_secondary_btn().toggle(schritt > 0);
	};
	const fehlt = () => {
		const [id] = TCT_SCHRITTE[schritt];
		const leer = TCT_PFLICHT[id].filter((f) => !String(dlg.get_value(f) || "").trim());
		leer.forEach((f) => dlg.fields_dict[f].$wrapper.addClass("has-error"));
		if (leer.length) frappe.show_alert({ message: __("Bitte füllen Sie dieses Feld aus: {0}", [leer.map((f) => dlg.fields_dict[f].df.label).join(", ")]), indicator: "red" });
		return leer.length > 0;
	};
	const weiter = () => {
		const [id] = TCT_SCHRITTE[schritt];
		if (id === "traeger" && dlg.get_value("art") === "echt") {
			dlg.hide();
			window.location.href = "/crm/deals";
			return;
		}
		if (fehlt()) return;
		if (id === "traeger") {
			const name = dlg.get_value("name").trim().toLocaleLowerCase("de");
			const gleich = (liste.zeilen || []).find((z) => (z.traeger || "").trim().toLocaleLowerCase("de") === name);
			if (gleich && gleicherNameOk !== name) {
				frappe.confirm(`<strong>${tcp.esc(__("Träger mit gleichem Namen vorhanden"))}</strong><p>${tcp.esc(__("Den Träger „{0}“ gibt es schon (Kurzname {1}). Ein zweiter Träger mit gleichem Namen ist meist ein Versehen.", [gleich.traeger, gleich.kurzname || ""]))}</p>`,
					() => { gleicherNameOk = name; schritt += 1; zeigen(); });
				return;
			}
		}
		if (schritt < TCT_SCHRITTE.length - 1) {
			schritt += 1;
			zeigen();
			return;
		}
		const werte = dlg.get_values(true);
		frappe.call({ method: TCT + "anlegen", args: { werte }, freeze: true }).then((r) => {
			const e = r.message || {};
			dlg.hide();
			frappe.show_alert({ message: __("Träger angelegt; die Einladung an {0} ist erfasst, nicht versendet.", [e.email]), indicator: "green" }, 8);
			tctListe(s);
		});
	};
	dlg.$wrapper.on("input change", ".has-error input, .has-error select", (e) => $(e.target).closest(".has-error").removeClass("has-error"));
	dlg.show();
	zeigen();
}

// --- Akte ----------------------------------------------------------------------------------

function tctAkte(s, kn) {
	const { $inhalt } = s;
	tcp.laden($inhalt);
	frappe.call(TCT + "akte", { name: kn }).then((r) => tctAkteZeichnen(s, kn, r.message), (e) => tcp.fehler($inhalt, e, () => tctAkte(s, kn)));
}

function tctRufen(methode, args, erfolg, s, kn) {
	return frappe.call({ method: TCT + methode, args, freeze: true }).then((r) => {
		if (erfolg) frappe.show_alert({ message: erfolg, indicator: "green" });
		tctAkte(s, kn);
		return r.message;
	});
}

function tctAkteZeichnen(s, kn, d) {
	const { $inhalt } = s;
	const st = d.status;
	const a = d.akte || {};
	const zugang = a.zugang || {};
	const rechte = d.rechte;
	const kurz = st.kurzname || a.kurzname || kn;
	const zeitzone = a.zeitzone || "Europe/Berlin";
	const beschreibung = tcp.esc(__("{0} · angelegt am {1} · {2}", [kurz, tcp.datum(a.angelegt_am || st.creation), zeitzone]));
	const kopfAktionen = rechte.handeln ? tcp.knopf(__("Bearbeiten"), { symbol: "pencil", aktion: "bearbeiten" }) : "";
	const fehler = d.fehler ? tcp.hinweis(tcp.esc(__("Die Angaben aus dem Produkt konnten nicht geladen werden: {0}", [d.fehler])), "fehler") : "";
	const gesperrt = st.zustand === "gesperrt" ? tcp.hinweis(tcp.esc(__("Der Träger ist gesperrt. Niemand kann sich anmelden; Handlungen beim Träger sind erst nach dem Entsperren möglich.")), "warnung") : "";

	const html = [
		tcp.kopf({ titel: d.name, beschreibung, aktionen: kopfAktionen, zurueck: { href: "/app/tc-traeger", text: __("Zur Trägerliste") } }),
		`<div class="tcp-kopf-zustand">${tctZustand(st)}</div>`,
		fehler,
		gesperrt,
		tctAntraege(d),
		tctWeg(st, a),
		`<div class="tcp-paar">${tctZugang(st, a, zugang, rechte)}${tctPaket(st, rechte)}</div>`,
		`<div class="tcp-paar">${tctEinrichtungKurz(a)}${tctDomains()}</div>`,
		`<div class="tcp-paar">${tctVerwaltung()}${tctVorlagen()}</div>`,
		tctSmart(d, a, rechte),
		tctGrunddaten(a),
		tctUebernahme(d, a, kurz),
		tctGefahr(st, rechte),
	].join("");
	$inhalt.html(html);
	tctAkteAktionen(s, kn, d);
}

function tctAntraege(d) {
	if (!(d.antraege || []).length) return "";
	const zeilen = d.antraege.filter((x) => x.zustand === "wartet").map((x) => {
		const ich = d.ich.toLowerCase();
		const knoepfe = [];
		if (x.zweite_person === ich) {
			knoepfe.push(tcp.knopf(__("Bestätigen und ausführen"), { art: "gefahr", aktion: `antrag:bestaetigen:${x.id}`, klein: true }));
			knoepfe.push(tcp.knopf(__("Ablehnen"), { aktion: `antrag:ablehnen:${x.id}`, klein: true }));
		}
		if (x.beantragt_von === ich) knoepfe.push(tcp.knopf(__("Abbrechen"), { aktion: `antrag:abbrechen:${x.id}`, klein: true }));
		const wer = x.zweite_person === ich ? __("{0} bittet Sie um Bestätigung.", [x.beantragt_von]) : __("Wartet auf Bestätigung durch {0}", [x.zweite_person]);
		return `<div class="tcp-zeile"><div>${tcp.kapsel(__(TCT_ART[x.art] || x.art), "warten")} <span class="tcp-gedaempft">${tcp.esc(wer)} · ${tcp.esc(__("angefordert {0}", [tcp.zeitpunkt(x.beantragt_am)]))}</span></div><div class="tcp-knoepfe">${knoepfe.join("")}</div></div>`;
	});
	if (!zeilen.length) return "";
	return tcp.karte({ symbol: "shield", titel: __("Wartet auf eine zweite Person"), unter: tcp.esc(__("Zugang zurücksetzen, Notfallweg, Einrichtung zurücksetzen und Löschen laufen erst mit der Bestätigung einer zweiten Person.")), inhalt: zeilen.join("") });
}

function tctWeg(st, a) {
	const eingeladen = st.einladung === "angenommen";
	const stand = st.einrichtung_stand;
	const schritte = [
		{ titel: __("Angelegt"), text: tcp.datum(a.angelegt_am || st.creation), erledigt: true },
		{ titel: __("Eingeladen"), text: eingeladen ? __("Zugang eingerichtet") : __("wartet auf den ersten Klick"), erledigt: eingeladen },
		{ titel: __("In Einrichtung"), text: stand === "abgeschlossen" ? __("abgeschlossen") : stand === "laeuft" ? __("läuft") : __("noch nicht begonnen"), erledigt: stand === "abgeschlossen", laeuft: stand === "laeuft" },
		{ titel: __("In Betrieb"), text: stand === "abgeschlossen" ? __("der Träger arbeitet im System") : __("nach „Jetzt starten“"), erledigt: stand === "abgeschlossen" },
	];
	const weg = `<div class="tcp-weg">${schritte.map((x) => `<div class="tcp-weg-schritt${x.erledigt ? " tcp-erledigt" : ""}${x.laeuft ? " tcp-laeuft" : ""}"><strong>${tcp.esc(x.titel)}</strong><span>${tcp.esc(x.text)}</span></div>`).join("")}</div>`;
	return tcp.karte({ symbol: "spark", titel: __("Weg der Einrichtung"), inhalt: weg + tcp.angaben([{ name: __("Weg"), wert: TCT_WEG[a.weg] || "" }]) });
}

function tctZugang(st, a, zugang, rechte) {
	const stand = zugang.stand || "unbekannt";
	let kapsel, text;
	const knoepfe = [];
	if (stand === "aktiv") {
		kapsel = tcp.kapsel(__("Zugang aktiv"), "erfolg");
		text = __("Die Person hat ihren Zugang eingerichtet. Bei Bedarf setzen Sie ihn zurück; dann erhält sie eine neue Einladung.");
		if (rechte.zugang) knoepfe.push(tcp.knopf(__("Zugang zurücksetzen"), { art: "gefahr-rand", aktion: "zugang-zuruecksetzen", klein: true }));
	} else if (stand === "eingeladen") {
		kapsel = tcp.kapsel(__("Eingeladen"), "warten");
		text = __("Die Einladung ist noch nicht angenommen. Sie können sie erneut senden oder den Link selbst weitergeben.");
		if (rechte.handeln) {
			knoepfe.push(tcp.knopf(__("Einladung erneut senden"), { aktion: "einladung", klein: true }));
			knoepfe.push(tcp.knopf(__("Link zeigen"), { aktion: "link", klein: true }));
			knoepfe.push(tcp.knopf(__("Code statt Link"), { aktion: "code", klein: true }));
		}
	} else if (stand === "kein") {
		kapsel = tcp.kapsel(__("Kein Zugang"), "aus");
		text = __("Der Träger hat noch kein Konto für die Geschäftsführung. Legen Sie das Erstkonto an; danach erhalten Sie den Einrichtungslink zum Weitergeben.");
		if (rechte.handeln) knoepfe.push(tcp.knopf(__("Erstkonto anlegen"), { art: "haupt", aktion: "verwaltung", klein: true }));
	} else {
		kapsel = tcp.kapsel(__("Unbekannt"), "aus");
		text = __("Der Stand des Zugangs lässt sich gerade nicht ermitteln.");
	}
	let notfall = "";
	if (zugang.notfallweg_moeglich && stand === "aktiv") {
		const n = zugang.verwaltende || 1;
		notfall = `<h3 class="tcp-unterkopf">${tcp.esc(__("Notfallweg"))}</h3><p class="tcp-gedaempft">${tcp.esc(n === 1
			? __("Der Träger hat 1 verwaltende Person. Ist sie selbst ausgesperrt, kann beim Träger niemand die Freigabe erteilen. Dann gilt der Notfallweg in drei Schritten: schriftlicher Antrag der vertretungsberechtigten Person mit Abgleich im Register, Bestätigung durch eine zweite Person beim Betreiber, danach Zurücksetzen.")
			: __("Der Träger hat {0} verwaltende Personen. Ist eine von ihnen ausgesperrt, gilt der Notfallweg in drei Schritten.", [n]))}</p>${rechte.zugang ? tcp.knopf(__("Notfallweg starten"), { aktion: "notfallweg", klein: true }) : ""}`;
	}
	const inhalt = `<p class="tcp-fett">${tcp.esc(__("Erste verwaltende Person"))}</p><p>${kapsel}</p><p class="tcp-gedaempft">${tcp.esc(text)}</p><div class="tcp-knoepfe">${knoepfe.join("")}</div>${notfall}`;
	return tcp.karte({ symbol: "key", titel: __("Zugang der Geschäftsführung"), aktion: tcp.knopf(__("Mail ansehen"), { aktion: "mail", klein: true }), inhalt });
}

function tctPaket(st, rechte) {
	const angaben = [
		{ name: __("Paket"), wert: TCT_PAKET[st.paket] || __("Noch kein Paket") },
		{ name: __("Herkunft"), wert: st.kunde ? __("Abo im ERP") : "" },
	];
	if (st.naechstes_paket) angaben.push({ name: __("Geplant"), wert: __("Wechsel zu {0} ab {1}", [TCT_PAKET[st.naechstes_paket], tcp.datum(st.naechstes_ab)]) });
	const aktion = rechte.paket && st.zustand !== "gesperrt" && (st.kunde || st.zustand === "test") ? tcp.knopf(__("Paket wechseln"), { aktion: "paket", klein: true }) : "";
	const zurueck = rechte.paket && st.naechstes_paket ? `<div class="tcp-knoepfe">${tcp.knopf(__("Wechsel zurücknehmen"), { aktion: "wechsel-zurueck", klein: true })}</div>` : "";
	return tcp.karte({ symbol: "box", titel: __("Paket"), aktion, inhalt: `<div class="tcp-liste-angaben">${angaben.map((x) => `<div><span class="tcp-fett">${tcp.esc(x.name)}</span><span>${tcp.esc(x.wert || "—")}</span></div>`).join("")}</div>${zurueck}` });
}

function tctEinrichtungKurz(a) {
	const p = a.pruefpunkte || {};
	const konten = ((p.punkte || {}).konten) || {};
	const offen = p.offen || 0;
	const inhalt = `<p class="tcp-gedaempft">${tcp.esc(__("Die Einrichtungspunkte des Trägers, hier nur als Zähler ohne Namen."))}</p>
		<p>${offen ? tcp.kapsel(__("{0} von {1} Prüfpunkten offen.", [offen, p.gesamt || 7]), "warnung") : tcp.kapsel(__("Alle Prüfpunkte von 2 bis 8 sind erfüllt."), "erfolg")}</p>
		<p class="tcp-gedaempft">${tcp.esc(__("Aktive Mitarbeiterkonten beim Träger: {0}. Erfüllt ab {1} Konten (erste verwaltende Person und mindestens ein weiteres).", [konten.aktiv || 0, konten.mindestens || 2]))}</p>`;
	return tcp.karte({ symbol: "check", titel: __("Stand der Einrichtung beim Träger"), inhalt });
}

// Gesperrte E-Mail-Domains gelten für alle Träger und werden unter Plattform-Einstellungen gepflegt.
function tctDomains() {
	const inhalt = `<p class="tcp-gedaempft">${tcp.esc(__("An diese Domains gehen keine automatischen E-Mails, und es entsteht keine Einladung. Subdomains gelten mit."))}</p><div class="tct-domains">${tcp.esc(__("Wird geladen …"))}</div>`;
	return tcp.karte({ symbol: "mail", titel: __("Gesperrte E-Mail-Domains"), aktion: tcp.knopf(__("Domain sperren"), { art: "gefahr-rand", aktion: "domains", klein: true }), inhalt });
}

function tctVerwaltung() {
	return tcp.karte({
		symbol: "person",
		titel: __("Verwaltende Person wiederherstellen"),
		inhalt: `<p class="tcp-gedaempft">${tcp.esc(__("Nur wenn sich der Träger nicht selbst helfen kann: keine verwaltende Person mehr oder niemand mit allen Rechten der Rolle „Geschäftsführung“ (dann nur für ein vorhandenes Konto). Erst Vorschau, dann Bestätigung; kritischer Eintrag im Protokoll."))}</p><div class="tcp-knoepfe">${tcp.knopf(__("Vorschau anzeigen"), { aktion: "verwaltung" })}</div>`,
	});
}

function tctVorlagen() {
	return tcp.karte({
		symbol: "shield",
		titel: __("Rolle „Geschäftsführung“ ergänzen"),
		inhalt: `<p class="tcp-gedaempft">${tcp.esc(__("Das geschieht nach jeder Aktualisierung auch von selbst. Nur Rechte, die eine Rolle noch nie hatte; bewusst entzogene bleiben entzogen. Erst Vorschau, dann Bestätigung."))}</p><div class="tcp-knoepfe">${tcp.knopf(__("Vorschau anzeigen"), { aktion: "vorlagen" })}</div>`,
	});
}

function tctSmart(d, a, rechte) {
	const sm = a.smart || {};
	const kunde = d.kunde || {};
	const aktiv = kunde.tc_ki_aus !== undefined ? !kunde.tc_ki_aus : !!sm.aktiv;
	const modell = kunde.tc_ki_modell || sm.modell || "";
	const verlauf = sm.verlauf || [];
	const hoechst = Math.max(1, ...verlauf.map((x) => x.anfragen || 0));
	const balken = verlauf.map((x, i) => {
		const hoehe = Math.round(((x.anfragen || 0) / hoechst) * 60);
		const tag = frappe.datetime.str_to_user(x.tag).slice(0, 6);
		return `<div class="tcp-verlauf-tag${i === verlauf.length - 1 ? " tcp-heute" : ""}" title="${tcp.esc(x.anfragen)}"><span class="tcp-verlauf-balken" data-hoehe="${hoehe}"></span><small>${tcp.esc(tag)}</small></div>`;
	}).join("");
	const aus = rechte.smart ? "" : " disabled";
	const inhalt = `${sm.global_aktiv === false ? tcp.hinweis(tcp.esc(__("Smart ist für alle Träger ausgeschaltet.")), "warnung") : ""}
		<label class="tcp-schalter"><input type="checkbox" class="tct-smart-aktiv"${aktiv ? " checked" : ""}${aus}> ${tcp.esc(__("Smart für diesen Träger einschalten"))}</label>
		<div class="tcp-feld"><label>${tcp.esc(__("Modell dieses Trägers"))} <span class="tcp-gedaempft">${tcp.esc(__("(optional)"))}</span></label>
		<input type="text" class="tcp-eingabe tct-smart-modell" list="tct-modelle" value="${tcp.esc(modell)}"${aus}><datalist id="tct-modelle">${(d.modelle || []).map((m) => `<option value="${tcp.esc(m)}">`).join("")}</datalist>
		<small class="tcp-gedaempft">${tcp.esc(__("Leer: Standardmodell ({0}).", [sm.standardmodell || "—"]))}</small></div>
		${rechte.smart ? `<div class="tcp-knoepfe">${tcp.knopf(__("Speichern"), { art: "haupt", aktion: "smart" })}</div>` : ""}
		<p class="tcp-gedaempft">${tcp.esc(__("Diesen Monat {0} Anfragen, {1}. Aktivste Nutzer: {2} (ohne Namen und Chatinhalte).", [tcp.zahl(sm.anfragen_monat || 0), tcp.dollar(sm.kosten_mikro_usd), sm.aktive_nutzer || 0]))}</p>
		<div class="tcp-verlauf" aria-label="${tcp.esc(__("Anfragen der letzten Tage"))}">${balken}</div>`;
	return tcp.karte({ titel: __("Smart"), art: "weiss", inhalt });
}

function tctGrunddaten(a) {
	const g = a.grunddaten;
	const angaben = g
		? [
				{ name: __("Anschrift"), wert: [g.strasse, [g.plz, g.ort].filter(Boolean).join(" ")].filter(Boolean).join(", ") },
				{ name: __("Telefon"), wert: g.telefon },
				{ name: __("E-Mail"), wert: g.email },
				{ name: __("Webseite"), wert: g.webseite },
				{ name: __("Rechtliche Angaben"), wert: [g.rechtsform, g.registergericht, g.registernummer].filter(Boolean).join(", ") },
				{ name: __("Trägerzertifikat"), wert: g.zertifikat },
		  ]
		: ["Anschrift", "Telefon", "E-Mail", "Webseite", "Rechtliche Angaben", "Trägerzertifikat"].map((n) => ({ name: __(n), wert: "" }));
	const hinweis = g ? "" : `<p class="tcp-gedaempft">${tcp.esc(__("Noch kein Trägerprofil. Der Träger trägt die Angaben in den Stammdaten nach."))}</p>`;
	return tcp.karte({ symbol: "building", titel: __("Grunddaten und Hauptsitz"), inhalt: hinweis + tcp.angaben(angaben) });
}

function tctPunkt(erfuellt, titel, zeilen) {
	return `<li class="tcp-punkt"><div>${tcp.kapsel(erfuellt ? __("Erfüllt") : __("Offen"), erfuellt ? "erfolg" : "warnung")} <span>${tcp.esc(titel)}</span></div>${(zeilen || []).filter(Boolean).map((z) => `<p class="tcp-gedaempft">${tcp.esc(z)}</p>`).join("")}</li>`;
}

function tctUebernahme(d, a, kurz) {
	const v = a.voraussetzungen || {};
	const p = (a.pruefpunkte || {}).punkte || {};
	const quellen = a.quellen || [];
	const quelle = quellen[0];
	const stichtag = v.stichtag ? __("Stichtag: {0}", [tcp.datum(v.stichtag)]) : __("Einstellung „Übernahme: Stichtag“ beim Träger (Einstellungen › Regeln). Empfohlen: der Monatsletzte vor dem Start im neuen System.");
	const voraus = [
		tctPunkt(v.traeger, __("Träger aktiv oder Testträger")),
		tctPunkt(v.uebernahmekonten > 0, __("Konto mit den Rechten der Übernahme vorhanden und aktiv"), [
			__("Aktive Konten mit beiden Rechten der Übernahme beim ganzen Träger: {0}. Die Geschäftsführung zählt mit, wenn ihre Rolle beide Rechte hat; ob das eigene Konto der verwaltenden Person für die Übernahme eingerichtet ist, zeigt die Zahl nicht.", [v.uebernahmekonten || 0]) +
				" " + __("Der Träger lädt das Konto ein und gibt ihm die Rechte „Übernahme vorbereiten“ und „Übernahme anwenden“ sowie das Änderungsrecht der jeweiligen Liste; nach Abschluss deaktiviert er es wieder."),
		]),
		tctPunkt(!!v.stichtag, __("Stichtag festgelegt"), [stichtag]),
		tctPunkt(!!v.laufkennung, __("Laufkennung im Protokoll der Ziele"), [v.laufkennung ? "" : __("Noch nicht erfüllt: Die Einträge zu einzelnen übernommenen Einträgen nennen den Lauf noch nicht. Den Lauf selbst nennt das Protokoll schon beim Probelauf, Anwenden, Zurücknehmen und Verwerfen.")]),
	].join("");
	const pp = (x) => x || {};
	const ma = pp(p.massnahmen).aktiv || 0;
	const punkte = [
		tctPunkt(pp(p.profil).erfuellt, __("2. Trägerprofil"), [pp(p.profil).erfuellt ? __("Für heute gilt eine Fassung der Träger-Stammdaten.") : __("Für heute gibt es noch keine Fassung der Träger-Stammdaten (Name, AZAV-Nummer, Anschrift).")]),
		tctPunkt(pp(p.standorte).erfuellt, __("3. Standorte"), [__("Aktive Standorte: {0}", [pp(p.standorte).aktiv || 0])]),
		tctPunkt(pp(p.massnahmen).erfuellt, __("4. Maßnahmen"), [__("Aktive Maßnahmen: {0}", [ma])]),
		tctPunkt(pp(p.preise).erfuellt, __("5. Preise je Maßnahme"), [ma === 0 ? __("Erst eine Maßnahme anlegen, dann ihren Preis ab dem ersten Tag.") : pp(p.preise).ohne_preis ? __("Offen: {0} aktive Maßnahmen ohne Preis für heute. Ohne Preis können Sie keine Teilnahmen anlegen oder übernehmen.", [pp(p.preise).ohne_preis]) : __("Jede aktive Maßnahme hat für heute einen Preis.")]),
		tctPunkt(pp(p.konten).erfuellt, __("6. Konten"), [
			__("Aktive Mitarbeiterkonten beim Träger: {0}. Erfüllt ab {1} Konten (erste verwaltende Person und mindestens ein weiteres).", [pp(p.konten).aktiv || 0, pp(p.konten).mindestens || 2]),
			pp(p.konten).ohne_rolle ? __("Hinweis: {0} Konten ohne Rolle.", [pp(p.konten).ohne_rolle]) : "",
			pp(p.konten).offene_einladungen ? __("Hinweis: {0} Konten haben ihren Zugang noch nicht eingerichtet (Einladung nicht eingelöst).", [pp(p.konten).offene_einladungen]) : "",
		]),
		tctPunkt(pp(p.rechte).erfuellt, __("7. Rechte der Übernahme"), [__("Aktive Konten mit den Rechten „Übernahme vorbereiten“ und „Übernahme anwenden“ beim ganzen Träger: {0}", [pp(p.rechte).konten || 0])]),
		tctPunkt(pp(p.stichtag).erfuellt, __("8. Stichtag der Übernahme"), [pp(p.stichtag).datum ? __("Stichtag: {0}", [tcp.datum(pp(p.stichtag).datum)]) : __("Noch nicht festgelegt. Tragen Sie unter Einstellungen › Regeln „Übernahme: Stichtag“ ein. Empfohlen: der Monatsletzte vor dem Start im neuen System.")]),
	].join("");
	const offen = (a.pruefpunkte || {}).offen || 0;
	const schritte = quelle
		? quelle.schritte.map((sch, i) => `<li><h4>${tcp.esc(__("Schritt {0}: {1}", [i + 1, sch.label]))}</h4>${sch.ausserhalb
			? `<p class="tcp-gedaempft">${tcp.esc(__("Kein Lauf der Übernahme: Die Altnachweise werden je Teilnahme als PDF in der Akte abgelegt (Dokumente, Kennzeichen „Archiv“)."))}</p>`
			: `<ul class="tcp-arten">${sch.arten.map((art) => {
				const [text, ton] = TCT_UEBERNAHME[art.verfuegbar ? art.zustand : "UNAVAILABLE"] || ["offen", "aus"];
				const zusatz = art.laeufe ? `<p class="tcp-gedaempft">${tcp.esc(__("{0} Läufe, davon {1} angewendet; {2} angelegt, {3} geändert", [art.laeufe, art.angewendet, art.angelegt, art.geaendert]))}</p>` : "";
				return `<li>${tcp.kapsel(__(text), ton)} <span>${tcp.esc(art.verfuegbar ? art.label : __("{0} (Art folgt)", [art.label]))}</span>${zusatz}</li>`;
			}).join("")}</ul>`}</li>`).join("")
		: "";
	const inhalt = `<p class="tcp-gedaempft">${tcp.esc(__("Nur Zähler und Zustände, keine Inhalte und keine Personen. Die Übernahme selbst läuft beim Träger unter einem Konto der verwaltenden Person mit den Rechten der Übernahme (Einstellungen › Übernahme von Listen)."))}</p>
		<div class="tcp-feld"><label>${tcp.esc(__("Quellsystem"))}</label><select class="tcp-eingabe">${quellen.map((q) => `<option>${tcp.esc(q.label)}</option>`).join("")}</select>
		<small class="tcp-gedaempft">${tcp.esc(__("Bestimmt, welche Arten angeboten werden. Die Wahl wird nicht gespeichert; jeder Lauf trägt seine Art."))}</small></div>
		<h3 class="tcp-unterkopf">${tcp.esc(__("Voraussetzungen"))}</h3><ul class="tcp-punkte">${voraus}</ul>
		<h3 class="tcp-unterkopf">${tcp.esc(__("Stand der Einrichtung beim Träger"))}</h3>
		<p class="tcp-gedaempft">${tcp.esc(__("Die Einrichtungspunkte des Trägers, hier nur als Zähler ohne Namen. Aus ihnen rechnet der Einrichtungsassistent seinen Fortschritt. Einrichten kann nur die verwaltende Person beim Träger."))}</p>
		<p>${tcp.esc(offen ? __("{0} von {1} Prüfpunkten offen.", [offen, 7]) : __("Alle Prüfpunkte von 2 bis 8 sind erfüllt."))}</p><ul class="tcp-punkte">${punkte}</ul>
		<h3 class="tcp-unterkopf">${tcp.esc(__("Schritte in fester Reihenfolge"))}</h3>
		<p class="tcp-gedaempft">${tcp.esc(__("Spätere Arten verweisen auf frühere. Bitte in dieser Reihenfolge übernehmen."))}</p>
		${tcp.hinweis(tcp.esc(__("Vor den Teilnahmen: Preise je Maßnahme unter Stammdaten anlegen. Ohne Preis ab dem Beginn lehnt der Probelauf der Teilnahmen die Zeile ab.")))}
		<ol class="tcp-schritte">${schritte}</ol>
		${tcp.hinweis(tcp.esc(__("Die Einrichtung macht der Träger „{0}“ (Kurzname {1}) selbst: Die verwaltende Person meldet sich mit ihrem Konto an und öffnet Einstellungen › Einrichtung; die Listen übernimmt der Schritt „Daten“. Im Weg „Daten spielen wir ein“ spielt das Übernahmekonto unter Einstellungen › Übernahme von Listen ein. Die Plattform schreibt nichts in die Daten des Trägers.", [d.name, kurz])))}
		<div class="tcp-knoepfe">${tcp.knopf(__("Bericht exportieren (CSV)"), { aktion: "bericht" })}${tcp.knopf(__("Aktualisieren"), { aktion: "neu" })}</div>
		<p class="tcp-gedaempft">${tcp.esc(__("Laufkennung, Art, Zustand, Zeitpunkte und Zähler je Lauf, neueste zuerst; ohne Inhalte und ohne Personen. Jeder Export steht im Protokoll des Trägers."))}</p>`;
	return tcp.karte({ titel: __("Einrichtung und Datenübernahme"), inhalt });
}

function tctGefahr(st, rechte) {
	if (!rechte.handeln) return "";
	const zeilen = [];
	if (st.zustand === "gesperrt") zeilen.push([__("Entsperren"), __("Alle Personen melden sich danach neu an."), "entsperren", "zweit"]);
	else zeilen.push([__("Sperren"), __("Alle Personen des Trägers werden sofort abgemeldet und können sich bis zum Entsperren nicht anmelden."), "sperren", "gefahr-rand"]);
	if (st.zustand === "test") zeilen.push([__("Freischalten"), __("Danach ist der Träger kein Testträger mehr und das Hinweisband entfällt."), "freischalten", "zweit"]);
	if (rechte.gefahr) {
		zeilen.push([__("Einrichtung zurücksetzen"), __("Entfernt alle Daten, Dateien und Konten. Der Träger mit Paket und Herkunft bleibt und beginnt die Einrichtung neu. Nur für Betreiber, mit dem Kurznamen als Bestätigung."), "einrichtung_zuruecksetzen", "gefahr-rand", __("Einrichtung zurücksetzen …")]);
		zeilen.push([__("Träger löschen"), __("Löscht den Träger mit allen Daten, Dateien und Konten endgültig. Nur für Betreiber, mit dem Kurznamen als Bestätigung."), "loeschen", "gefahr", __("Träger löschen …")]);
	}
	const inhalt = zeilen.map(([titel, text, aktion, art, knopf]) => `<div class="tcp-zeile"><div><strong>${tcp.esc(titel)}</strong><p class="tcp-gedaempft">${tcp.esc(text)}</p></div>${tcp.knopf(knopf || titel, { art, aktion: "gefahr:" + aktion, klein: true })}</div>`).join("");
	return tcp.karte({ symbol: "warning", titel: __("Zustand des Trägers"), art: "gefahr", inhalt });
}

// --- Handlungen ------------------------------------------------------------------------------

function tctAkteAktionen(s, kn, d) {
	const { $inhalt } = s;
	const st = d.status;
	const a = d.akte || {};
	const kurz = st.kurzname || kn;
	const neu = () => tctAkte(s, kn);
	const auf = (aktion, f) => $inhalt.find(`[data-aktion="${aktion}"]`).on("click", f);

	$inhalt.find(".tcp-verlauf-balken").each((_, el) => el.style.setProperty("--hoehe", `${$(el).data("hoehe")}px`));

	frappe.db.get_doc("TC Plattform Einstellungen").then((p) => {
		const domains = (p.gesperrte_domains || p.domains || []).map((x) => x.domain).filter(Boolean);
		$inhalt.find(".tct-domains").html(domains.length
			? `<table class="tcp-tabelle tcp-klein"><thead><tr><th>${tcp.esc(__("Domain"))}</th></tr></thead><tbody>${domains.map((x) => `<tr><td class="tcp-fett">${tcp.esc(x)}</td></tr>`).join("")}</tbody></table>`
			: `<p class="tcp-gedaempft">${tcp.esc(__("Keine Domain gesperrt."))}</p>`);
	}, () => $inhalt.find(".tct-domains").empty());
	auf("domains", () => frappe.set_route("Form", "TC Plattform Einstellungen"));

	auf("bearbeiten", () => {
		const dlg = new frappe.ui.Dialog({
			title: __("Träger bearbeiten"),
			fields: [
				{ fieldname: "traeger_name", fieldtype: "Data", label: __("Name"), reqd: 1, default: d.name, description: __("Der Kurzname für die Anmeldung bleibt unverändert.") },
				{ fieldname: "zeitzone", fieldtype: "Data", label: __("Zeitzone"), default: a.zeitzone || "Europe/Berlin", description: __("Zum Beispiel Europe/Berlin.") },
			],
			primary_action_label: __("Speichern"),
			primary_action: (w) => {
				dlg.hide();
				tctRufen("bearbeiten", { name: kn, traeger_name: w.traeger_name, zeitzone: w.zeitzone, stand: a.stand }, __("Gespeichert"), s, kn);
			},
		});
		dlg.show();
	});

	auf("mail", () => {
		frappe.msgprint({
			title: __("Einladung per E-Mail"),
			message: `<p class="text-muted">${tcp.esc(__("Vorschau der ersten Mail an den Träger"))}</p>${tcp.angaben([
				{ name: __("An"), wert: __("E-Mail-Adresse der ersten verwaltenden Person aus der Anlage") },
				{ name: __("Betreff"), wert: __("Ihr Zugang zu {0}: Einrichtung starten", ["Träger Complete"]) },
				{ name: __("Erster Klick"), wert: __("Zugang festlegen: Passkey oder Passwort, zweiter Faktor") },
				{ name: __("Danach"), wert: __("direkt in die Einrichtung, Grunddaten bestätigen") },
				{ name: __("Jeder weitere Klick"), wert: __("Anmeldung, dann weiter an der letzten Stelle") },
				{ name: __("Ersatz"), wert: __("in der Trägerakte „Link zeigen“ oder „Code statt Link“") },
			])}<h4>${tcp.esc(__("Willkommen bei {0}", ["Träger Complete"]))}</h4><p>${tcp.esc(__("Für Ihren Bildungsträger ist in {0} alles vorbereitet. Über diesen Link starten Sie die Einrichtung:", ["Träger Complete"]))}</p><p><strong>${tcp.esc(__("Einrichtung starten"))}</strong></p><p>${tcp.esc(__("Beim ersten Mal legen Sie Ihren Zugang fest. Sie können jederzeit unterbrechen: Über denselben Link machen Sie nach der Anmeldung dort weiter, wo Sie aufgehört haben."))}</p>`,
			wide: true,
		});
	});

	auf("einladung", () => frappe.confirm(__("Einladung erneut an die bekannte Adresse senden?"), () => tctRufen("einladung_erneut", { name: kn }, __("Die Einladung ist unterwegs."), s, kn)));

	const zeigen = (aktion) => frappe.call({ method: TCT + "zugang", args: { name: kn, aktion }, freeze: true }).then((r) => {
		const w = r.message || {};
		const istCode = aktion === "code";
		frappe.msgprint({
			title: istCode ? __("Code der Einladung") : __("Link der Einladung"),
			message: `<p><code class="tcp-geheim">${tcp.esc(w.wert)}</code></p><p class="text-muted">${tcp.esc(istCode
				? __("Die Person gibt den Code mit ihrer E-Mail-Adresse unter „Zugang mit Einladung einrichten“ auf der Anmeldeseite ein.")
				: __("Beim ersten Klick legt die Person ihren Zugang fest. Danach führt derselbe Link über die Anmeldung zurück an die Stelle, an der sie aufgehört hat."))}</p><p>${tcp.esc(__("Gültig bis {0}, nur einmal.", [tcp.zeitpunkt(w.gueltig_bis)]))}</p>${tcp.hinweis(tcp.esc(__("Diese Angabe wird nur jetzt angezeigt. Bitte übergeben Sie sie auf sicherem Weg.")), "warnung")}`,
		});
	});
	auf("link", () => zeigen("link"));
	auf("code", () => zeigen("code"));

	const zweitePerson = () => frappe.call(TCT + "personen_fuer_freigabe").then((r) => (r.message || []).map((p) => ({ value: p.name, label: p.full_name ? `${p.full_name} (${p.name})` : p.name })));
	const beantragen = (art, felder, text) => zweitePerson().then((personen) => {
		const dlg = new frappe.ui.Dialog({
			title: __(TCT_ART[art]),
			fields: [
				{ fieldtype: "HTML", options: `<p>${tcp.esc(text)}</p>` },
				...felder,
				{ fieldname: "zweite_person", fieldtype: "Select", label: __("Zweite Person beim Betreiber"), reqd: 1, options: [""].concat(personen.map((p) => p.value)), description: __("Nur aktive Konten mit Technik oder System Manager, nicht Ihr eigenes. Ausgeführt wird erst mit ihrer Bestätigung.") },
			],
			primary_action_label: __("Bestätigung anfordern"),
			primary_action: (w) => {
				dlg.hide();
				tctRufen("beantragen", Object.assign({ name: kn, art }, w), __("Anfrage an {0} gesendet", [w.zweite_person]), s, kn);
			},
		});
		dlg.show();
	});
	auf("zugang-zuruecksetzen", () => beantragen("zugang_zuruecksetzen", [], __("Passwort, Passkey und zweiter Faktor des Kontos werden entfernt, alle Anmeldungen enden. Danach ist eine neue Einladung nötig. Die Daten des Trägers und der Stand der Einrichtung bleiben unverändert.")));
	auf("notfallweg", () => beantragen("notfallweg", [
		{ fieldname: "vertretung", fieldtype: "Data", label: __("Vertretungsberechtigte Person"), reqd: 1 },
		{ fieldname: "antrag_vom", fieldtype: "Date", label: __("Antrag vom"), reqd: 1 },
		{ fieldname: "antrag_pdf", fieldtype: "Attach", label: __("Antrag als PDF"), reqd: 1, description: __("Unterschriebener Antrag als PDF, höchstens 10 MB") },
		{ fieldname: "registerabgleich", fieldtype: "Check", label: __("Abgleich mit dem Registereintrag: Die Person ist dort als vertretungsberechtigt eingetragen; Name und Träger stimmen mit dem Antrag überein.") },
	], __("Schriftlicher Antrag der vertretungsberechtigten Person mit Abgleich im Register, Bestätigung durch eine zweite Person beim Betreiber, danach Zurücksetzen.")));

	auf("verwaltung", () => frappe.call({ method: TCT + "verwaltung_vorschau", args: { name: kn }, freeze: true }).then((r) => {
		const v = r.message || {};
		if (!v.noetig) {
			frappe.msgprint(v.verwaltende === 1
				? __("Der Träger hat 1 verwaltende Person. Eine Wiederherstellung ist nicht nötig; Rollen vergibt dort die Geschäftsführung.")
				: __("Der Träger hat {0} verwaltende Personen. Eine Wiederherstellung ist nicht nötig; Rollen vergibt dort die Geschäftsführung.", [v.verwaltende]));
			return;
		}
		const dlg = new frappe.ui.Dialog({
			title: __("Verwaltende Person wiederherstellen"),
			fields: [
				{ fieldtype: "HTML", options: `<p>${tcp.esc(__("Der Träger hat keine verwaltende Person mehr. Sie können eine einsetzen."))}</p>` },
				{ fieldname: "modus", fieldtype: "Select", label: __("Verwaltende Person"), options: [{ value: "neu", label: __("Neues Konto anlegen") }, { value: "vorhanden", label: __("Vorhandenes Konto des Trägers") }], default: "neu" },
				{ fieldname: "person", fieldtype: "Data", label: __("Name"), depends_on: "eval:doc.modus=='neu'" },
				{ fieldname: "email", fieldtype: "Data", options: "Email", label: __("E-Mail-Adresse"), depends_on: "eval:doc.modus=='neu'" },
				{ fieldname: "konto_id", fieldtype: "Data", label: __("Kennung des Kontos"), depends_on: "eval:doc.modus=='vorhanden'", description: __("Für den ersten Zugang der ersten verwaltenden Person genügt die Karte „Zugang der Geschäftsführung“. Andere Kennungen erhalten Sie vom Träger.") },
			],
			primary_action_label: __("Verwaltende Person einsetzen"),
			primary_action: (w) => frappe.confirm(__("Das Konto erhält die Rolle „Geschäftsführung“. Der Vorgang steht im Protokoll des Trägers und der Plattform."), () => {
				dlg.hide();
				tctRufen("verwaltung_einsetzen", Object.assign({ name: kn }, w), __("Die verwaltende Person ist eingesetzt."), s, kn);
			}),
		});
		dlg.show();
	}));

	auf("vorlagen", () => frappe.call({ method: TCT + "vorlagen_vorschau", args: { name: kn }, freeze: true }).then((r) => {
		const v = r.message || {};
		if (!v.neue_rechte) {
			frappe.msgprint(__("Die Vorlagenrollen enthalten bereits alle neuen Rechte. Es ist nichts zu ergänzen."));
			return;
		}
		frappe.confirm(`<p>${tcp.esc(__("Vorlagenrollen mit neuen Rechten"))}: ${v.rollen} · ${tcp.esc(__("Neue Rechte"))}: ${v.neue_rechte}</p><p>${tcp.esc(__("{0} neue Rechte werden in den Vorlagenrollen ergänzt. Bewusst entzogene Rechte bleiben entzogen; nichts wird entfernt.", [v.neue_rechte]))}</p>`,
			() => tctRufen("vorlagen_abgleichen", { name: kn }, __("Die Rechte sind ergänzt."), s, kn));
	}));

	auf("paket", () => {
		const anzeige = (v) => {
			if (!v) return `<p class="tcp-gedaempft">${tcp.esc(__("Wählen Sie das neue Paket."))}</p>`;
			const ab = `<p><span class="tcp-fett">${tcp.esc(__("Gilt ab"))}:</span> ${tcp.esc(tcp.datum(v.ab))}${v.vorgemerkt ? ` ${tcp.kapsel(__("vorgemerkt bis nach dem Laufzeitende"), "warten")}` : ""}</p>
				<p class="tcp-gedaempft">${tcp.esc(v.upgrade ? __("Regel „Paketwechsel ab“: ein größeres Paket gilt ab heute.") : __("Regel „Paketwechsel ab“: ein kleineres Paket frühestens einen Monat nach Eingang, ab dem 16. oder ab dem 1."))}</p>`;
			const weg = v.wegfallend.length
				? `<p><strong>${tcp.esc(__("Danach ausgeblendet:"))}</strong> ${tcp.esc(__("{0}. Die Daten dazu bleiben erhalten und sind nach einem Wechsel zurück wieder da.", [v.wegfallend.join(", ")]))}</p>`
				: `<p class="tcp-gedaempft">${tcp.esc(__("Es kommen Funktionen hinzu; nichts fällt weg. Der Träger schaltet sie unter Funktionen ein."))}</p>`;
			return ab + weg;
		};
		let vorschau = null;
		const dlg = new frappe.ui.Dialog({
			title: __("Paket wechseln"),
			fields: [
				{ fieldname: "paket", fieldtype: "Select", label: __("Neues Paket"), reqd: 1,
					options: [{ value: "", label: __("Bitte wählen") }].concat(Object.entries(TCT_PAKET).filter(([value]) => value !== st.paket).map(([value, label]) => ({ value, label }))),
					onchange: () => {
						const paket = dlg.get_value("paket");
						vorschau = null;
						dlg.fields_dict.vorschau.$wrapper.html(tctFenster(anzeige(null)));
						if (paket) frappe.call(TCT + "wechsel_vorschau", { name: kn, paket }).then((r) => {
							vorschau = r.message;
							dlg.fields_dict.vorschau.$wrapper.html(tctFenster(anzeige(vorschau)));
						});
					} },
				{ fieldname: "vorschau", fieldtype: "HTML", options: tctFenster(anzeige(null)) },
				{ fieldtype: "HTML", options: `<p class="text-muted">${tcp.esc(st.kunde ? __("Der Wechsel geht über das Abo im ERP, damit Rechnung und Plattform gleich bleiben.") : __("Testträger ohne Abo: Der Wechsel geht direkt an die Plattform."))}</p>` },
			],
			primary_action_label: __("Wechsel planen"),
			primary_action: (w) => {
				dlg.hide();
				const ab = vorschau ? tcp.datum(vorschau.ab) : "";
				tctRufen("paket_wechseln", { name: kn, paket: w.paket }, __("Wechsel zu {0} ab {1} geplant", [TCT_PAKET[w.paket], ab]), s, kn);
			},
		});
		dlg.show();
	});
	auf("wechsel-zurueck", () => frappe.prompt([{ fieldname: "grund", fieldtype: "Small Text", label: __("Grund"), reqd: 1 }],
		(w) => tctRufen("wechsel_zuruecknehmen", { name: kn, grund: w.grund }, __("Wechsel zurückgenommen"), s, kn),
		__("Geplanten Wechsel zurücknehmen?"), __("Wechsel zurücknehmen")));

	auf("smart", () => tctRufen("smart_speichern", {
		name: kn,
		aktiv: $inhalt.find(".tct-smart-aktiv").is(":checked") ? 1 : 0,
		modell: $inhalt.find(".tct-smart-modell").val(),
	}, __("Die Einstellung des Trägers ist gespeichert."), s, kn));

	auf("bericht", () => frappe.call({ method: TCT + "uebernahme_bericht", args: { name: kn }, freeze: true }).then((r) => {
		const w = r.message || {};
		const blob = new Blob([w.csv || ""], { type: "text/csv;charset=utf-8" });
		const link = document.createElement("a");
		link.href = URL.createObjectURL(blob);
		link.download = w.dateiname || `uebernahme-${kurz}.csv`;
		link.click();
		URL.revokeObjectURL(link.href);
	}));
	auf("neu", neu);

	$inhalt.find('[data-aktion^="antrag:"]').on("click", (e) => {
		const [, aktion, id] = String($(e.currentTarget).data("aktion")).split(":");
		const frage = { bestaetigen: __("Jetzt ausführen? Das lässt sich nicht rückgängig machen."), ablehnen: __("Antrag ablehnen?"), abbrechen: __("Antrag zurückziehen?") }[aktion];
		frappe.confirm(frage, () => tctRufen("antrag_entscheiden", { name: kn, antrag: id, aktion }, __("Erledigt"), s, kn));
	});

	$inhalt.find('[data-aktion^="gefahr:"]').on("click", (e) => {
		const aktion = String($(e.currentTarget).data("aktion")).split(":")[1];
		if (aktion === "sperren") {
			frappe.confirm(`<strong>${tcp.esc(__("„{0}“ sperren?", [d.name]))}</strong><p>${tcp.esc(__("Alle Personen des Trägers werden sofort abgemeldet und können sich bis zum Entsperren nicht anmelden."))}</p>`,
				() => tctRufen("zustand_aendern", { name: kn, aktion, stand: a.stand }, __("Der Träger ist gesperrt."), s, kn));
		} else if (aktion === "entsperren") {
			frappe.prompt([{ fieldname: "ziel", fieldtype: "Select", label: __("Zustand nach dem Entsperren"), reqd: 1, options: [{ value: "aktiv", label: __("Aktiv") }, { value: "test", label: __("Testträger") }] }],
				(w) => tctRufen("zustand_aendern", { name: kn, aktion, ziel: w.ziel, stand: a.stand }, __("Der Träger ist entsperrt."), s, kn),
				__("„{0}“ entsperren?", [d.name]), __("Entsperren"));
		} else if (aktion === "freischalten") {
			frappe.confirm(__("Danach ist der Träger kein Testträger mehr und das Hinweisband entfällt."),
				() => tctRufen("zustand_aendern", { name: kn, aktion, stand: a.stand }, __("Der Träger ist freigeschaltet."), s, kn));
		} else if (aktion === "loeschen") {
			tctLoeschen(s, kn, d, kurz, zweitePerson);
		} else {
			beantragen(aktion, [
				{ fieldtype: "HTML", options: tctFenster(tcp.hinweis(tcp.esc(__("Alle Daten, Dateien und Konten werden entfernt. Der Träger beginnt die Einrichtung neu.")), "fehler")) },
				{ fieldname: "bestaetigung", fieldtype: "Data", label: __("Zur Bestätigung den Kurznamen „{0}“ eingeben", [kurz]), reqd: 1 },
				{ fieldname: "grund", fieldtype: "Small Text", label: __("Grund") },
			], __("Einrichtung von „{0}“ zurücksetzen?", [d.name]));
		}
	});
}

// --- Träger löschen ------------------------------------------------------------------------
// Wie das Fenster „Träger löschen“ der Plattform: Prüfpunkte (Testträger, Aufbewahrung, Übergabe der Daten mit
// „Übergabe erfassen“), „Was gelöscht wird“, Haken „verstanden“ und Kurzname; danach „Letzte Bestätigung“. Im Backoffice
// führt die zweite Person beim Betreiber aus (Antrag im Produkt), deshalb nennt die letzte Bestätigung sie.

const TCT_WEG_UEBERGABE = { EXPORT: "Gesamtexport", VERZICHT: "Verzicht" };

function tctPruefpunkte(l) {
	const u = l.uebergabe || {};
	const tag = u.am ? tcp.datum(u.am) : "";
	const weg = u.weg ? __(TCT_WEG_UEBERGABE[u.weg]) : "";
	const uebergabe = l.test ? [__("Übergabe der Daten: bei Testträgern nicht nötig"), "aus"]
		: !u.erfasst ? [__("Übergabe der Daten an den Träger noch nicht erfasst"), "warnung"]
			: u.nachweis ? [__("Daten an den Träger übergeben am {0} ({1})", [tag, weg]), "erfolg"]
				: [__("Daten an den Träger übergeben am {0} ({1}), Nachweis fehlt", [tag, weg]), "warnung"];
	const zeilen = [
		l.test ? [__("Testträger"), "erfolg"] : [__("Echter Träger, kein Testträger"), "warnung"],
		l.aufbewahrung ? [__("Unterlagen mit laufender Aufbewahrungsfrist, zum Beispiel Rechnungen (10 Jahre)"), "warnung"] : [__("Keine Unterlagen mit laufender Aufbewahrungsfrist"), "erfolg"],
		uebergabe,
	];
	const knopf = !l.test && (!u.erfasst || !u.nachweis) ? `<div class="tcp-knoepfe">${tcp.knopf(__("Übergabe erfassen"), { aktion: "uebergabe", klein: true })}</div>` : "";
	return `<ul class="tcp-pruefliste">${zeilen.map(([t, ton]) => `<li>${tcp.kapsel(t, ton)}</li>`).join("")}</ul>${knopf}`;
}

function tctWasGeloeschtWird(l) {
	const z = l.zahlen || {};
	const zeilen = [[__("Konten"), z.konten], [__("Teilnehmer"), z.teilnehmer], [__("Teilnahmen"), z.teilnahmen], [__("Dateien"), z.dateien], [__("Einrichtungsrunden"), z.runden]];
	return `<table class="tcp-tabelle tcp-klein"><thead><tr><th>${tcp.esc(__("Bereich"))}</th><th class="tcp-zahl">${tcp.esc(__("Anzahl"))}</th></tr></thead><tbody>${zeilen.map(([b, n]) => `<tr><td>${tcp.esc(b)}</td><td class="tcp-zahl">${tcp.zahl(n || 0)}</td></tr>`).join("")}</tbody></table>`;
}

function tctLoeschen(s, kn, d, kurz, zweitePerson) {
	let l = (d.akte || {}).loeschen || { test: d.status.zustand === "test", aufbewahrung: true, uebergabe: {}, zahlen: {} };
	const dlg = new frappe.ui.Dialog({
		title: __("„{0}“ endgültig löschen?", [d.name]),
		fields: [
			{ fieldtype: "HTML", options: `<p>${tcp.esc(__("Der Träger wird mit allen Daten, Dateien und Konten gelöscht. Es gibt keine Wiederherstellung."))}</p>` },
			{ fieldtype: "HTML", options: `<h5>${tcp.esc(__("Prüfpunkte"))}</h5>` },
			{ fieldname: "pruefpunkte", fieldtype: "HTML" },
			{ fieldtype: "HTML", options: `<h5>${tcp.esc(__("Was gelöscht wird"))}</h5>` },
			{ fieldname: "was", fieldtype: "HTML" },
			{ fieldname: "verstanden", fieldtype: "Check", label: __("Ich habe verstanden: Das Löschen ist endgültig."), onchange: () => pruefen() },
			{ fieldname: "bestaetigung", fieldtype: "Data", label: __("Zur Bestätigung den Kurznamen „{0}“ eingeben", [kurz]), onchange: () => pruefen() },
		],
		primary_action_label: __("Weiter"),
		primary_action: (w) => {
			if (!w.verstanden || (w.bestaetigung || "").trim() !== kurz) return;
			dlg.hide();
			tctLetzteBestaetigung(s, kn, d, (w.bestaetigung || "").trim(), zweitePerson);
		},
	});
	const zeichnen = () => {
		dlg.fields_dict.pruefpunkte.$wrapper.html(tctFenster(tctPruefpunkte(l)));
		dlg.fields_dict.was.$wrapper.html(tctFenster(tctWasGeloeschtWird(l)));
		dlg.fields_dict.pruefpunkte.$wrapper.find('[data-aktion="uebergabe"]').on("click", () => tctUebergabe(kn, () =>
			frappe.call(TCT + "akte", { name: kn }).then((r) => {
				l = ((r.message || {}).akte || {}).loeschen || l;
				zeichnen();
			})));
	};
	const pruefen = () => {
		const bereit = dlg.get_value("verstanden") && (dlg.get_value("bestaetigung") || "").trim() === kurz;
		dlg.get_primary_btn().prop("disabled", !bereit).removeClass("btn-primary").addClass("btn-danger");
	};
	dlg.show();
	zeichnen();
	pruefen();
	dlg.$wrapper.on("input", '[data-fieldname="bestaetigung"] input', pruefen);
}

function tctLetzteBestaetigung(s, kn, d, kurzname, zweitePerson) {
	zweitePerson().then((personen) => {
		let sekunden = 5;
		const dlg = new frappe.ui.Dialog({
			title: __("Letzte Bestätigung"),
			fields: [
				{ fieldtype: "HTML", options: `<p>${tcp.esc(__("„{0}“ wird endgültig gelöscht, sobald die zweite Person beim Betreiber bestätigt. Der Löschlauf lässt sich dann nicht anhalten.", [d.name]))}</p>` },
				{ fieldname: "zweite_person", fieldtype: "Select", label: __("Zweite Person beim Betreiber"), reqd: 1, options: [""].concat(personen.map((p) => p.value)),
					description: __("Nur aktive Konten mit Technik oder System Manager, nicht Ihr eigenes.") },
				{ fieldname: "grund", fieldtype: "Small Text", label: __("Grund") },
			],
			primary_action_label: __("Träger jetzt löschen · {0} s", [sekunden]),
			primary_action: (w) => {
				if (sekunden > 0) return;
				dlg.hide();
				tctRufen("beantragen", { name: kn, art: "loeschen", bestaetigung: kurzname, zweite_person: w.zweite_person, grund: w.grund },
					__("Anfrage an {0} gesendet", [w.zweite_person]), s, kn);
			},
		});
		const knopf = dlg.get_primary_btn().removeClass("btn-primary").addClass("btn-danger").prop("disabled", true);
		const uhr = setInterval(() => {
			sekunden -= 1;
			if (sekunden <= 0) {
				clearInterval(uhr);
				knopf.prop("disabled", false).text(__("Träger jetzt löschen"));
			} else knopf.text(__("Träger jetzt löschen · {0} s", [sekunden]));
		}, 1000);
		dlg.onhide = () => clearInterval(uhr);
		dlg.show();
	});
}

function tctUebergabe(kn, fertig) {
	const heute = frappe.datetime.get_today();
	const dlg = new frappe.ui.Dialog({
		title: __("Übergabe der Daten erfassen"),
		fields: [
			{ fieldname: "weg", fieldtype: "Select", label: __("Weg"), reqd: 1,
				options: [{ value: "", label: __("Bitte wählen") }, { value: "EXPORT", label: __("Gesamtexport an die Geschäftsführung") }, { value: "VERZICHT", label: __("Träger verzichtet schriftlich") }] },
			{ fieldname: "am", fieldtype: "Date", label: __("Am"), reqd: 1, default: heute, max_date: frappe.datetime.str_to_obj(heute) },
			{ fieldname: "nachweis", fieldtype: "Attach", label: __("Nachweis"), description: __("Empfangsbestätigung oder Verzicht als PDF, höchstens 10 MB."), options: { restrictions: { allowed_file_types: [".pdf"], max_file_size: 10 * 1024 * 1024 } } },
		],
		primary_action_label: __("Erfassen"),
		primary_action: (w) => {
			if (w.am > heute) {
				frappe.msgprint(__("Bitte geben Sie den Tag der Übergabe an."));
				return;
			}
			frappe.call({ method: TCT + "uebergabe_erfassen", args: { name: kn, weg: w.weg, am: w.am, nachweis: w.nachweis || null }, freeze: true }).then(() => {
				dlg.hide();
				frappe.show_alert({ message: w.nachweis ? __("Übergabe erfasst") : __("Übergabe erfasst; der Nachweis fehlt noch"), indicator: "green" });
				fertig();
			});
		},
	});
	dlg.show();
}
