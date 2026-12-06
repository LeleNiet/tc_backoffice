// Bausteine der Seiten von App Control im Aussehen der Plattform (Betreiberbereich von Träger Complete):
// Seitenkopf mit Symbol, Kennzahlkacheln, Bereichskarten, Tabellen mit Suche, Kapseln, Reiter, Hinweise.
// Gestaltung in public/css/plattform.css (Klassen tcp-…). Nur Anzeige: Rechte prüft immer der Server.
(function () {
	const PFADE = {
		board: ["M5 4h1a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z", "M12 4h1a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z"],
		box: ["M12 2.8 3.8 7v10L12 21.2l8.2-4.2V7z", "M3.8 7 12 11.2 20.2 7", "M12 11.2v10"],
		building: ["M4.5 20.5V4h10v16.5M14.5 9h5v11.5M2.5 20.5h19", "M8 8h3M8 12h3M8 16h3"],
		chart: ["M5 20v-6M10 20V9M15 20v-9M20 20V5"],
		check: ["M5 12.5l4.5 4.5L19 7"],
		"check-circle": ["M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0", "M8 12.3l2.7 2.7L16 9.5"],
		clock: ["M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0", "M12 7v5l3.5 2"],
		columns: ["M3.5 4.5h17v15h-17z", "M9.5 4.5v15M14.5 4.5v15"],
		doc: ["M6 3h8l4.5 4.5V21H6z", "M14 3v4.5h4.5", "M9 12.5h6.5M9 16.5h6.5"],
		download: ["M12 4v11M7.5 10.5 12 15l4.5-4.5", "M4.5 19.5h15"],
		upload: ["M12 15V4M7.5 8.5 12 4l4.5 4.5", "M4.5 19.5h15"],
		gear: ["M12 9a3 3 0 1 0 0 6a3 3 0 1 0 0-6z", "M10 5.7 10.2 3.2h3.6l.2 2.5 1.1.5 1.9-1.7 2.5 2.5-1.7 1.9.5 1.1 2.5.2v3.6l-2.5.2-.5 1.1 1.7 1.9-2.5 2.5-1.9-1.7-1.1.5-.2 2.5h-3.6l-.2-2.5-1.1-.5-1.9 1.7-2.5-2.5 1.7-1.9-.5-1.1-2.5-.2v-3.6l2.5-.2.5-1.1-1.7-1.9 2.5-2.5 1.9 1.7z"],
		info: ["M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0", "M12 11v6", "M12 7.8h.01"],
		key: ["M3.5 14.5a4 4 0 1 0 8 0a4 4 0 1 0 -8 0", "M10.5 11.7 19 3.2M15.5 6.7l2.5 2.5M17.8 4.4l2 2"],
		mail: ["M3.5 5.5h17v13h-17z", "M3.5 6.5 12 13l8.5-6.5"],
		monitor: ["M5 4.5h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2z", "M8.5 20h7M12 16.5V20"],
		pencil: ["M4 20l1-4.5L16 4.5l3.5 3.5-11 11z", "M14 6.5l3.5 3.5"],
		person: ["M8 8a4 4 0 1 0 8 0a4 4 0 1 0 -8 0", "M4 21c1.4-4 4.4-6 8-6s6.6 2 8 6"],
		pin: ["M12 21s-6.5-6.2-6.5-11a6.5 6.5 0 0 1 13 0c0 4.8-6.5 11-6.5 11z", "M10 10a2 2 0 1 0 4 0a2 2 0 1 0 -4 0"],
		plus: ["M12 5v14M5 12h14"],
		refresh: ["M19.5 12a7.5 7.5 0 1 1-2.2-5.3", "M19.5 4.5v4h-4"],
		search: ["M4 10.5a6.5 6.5 0 1 0 13 0a6.5 6.5 0 1 0 -13 0", "M15.5 15.5 21 21"],
		shield: ["M12 3 4 6v6c0 4.5 3.4 8.3 8 9 4.6-.7 8-4.5 8-9V6z", "m9 12 2 2 4-4"],
		sliders: ["M4 7h9.5M18.5 7H20M4 17h3.5M12.5 17H20", "M13.7 7a2.3 2.3 0 1 0 4.6 0a2.3 2.3 0 1 0 -4.6 0", "M7.7 17a2.3 2.3 0 1 0 4.6 0a2.3 2.3 0 1 0 -4.6 0"],
		target: ["M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0", "M7 12a5 5 0 1 0 10 0a5 5 0 1 0 -10 0", "M11 12a1 1 0 1 0 2 0a1 1 0 1 0 -2 0"],
		trash: ["M4 7h16M9 7V4h6v3", "M6 7l1 13.5h10L18 7", "M10 11v6M14 11v6"],
		users: ["M5.5 8a3.5 3.5 0 1 0 7 0a3.5 3.5 0 1 0 -7 0", "M2.5 20c1.1-3.6 3.7-5.5 6.5-5.5s5.4 1.9 6.5 5.5", "M15.5 4.8a3.5 3.5 0 0 1 0 6.4M18 14.8c1.7.8 2.9 2.5 3.5 5.2"],
		warning: ["M12 3.5 2.5 20h19z", "M12 10v4.5", "M12 17.2h.01"],
		"x-circle": ["M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0", "M9 9l6 6M15 9l-6 6"],
		dots: ["M6 12h.01M12 12h.01M18 12h.01"],
		"circle-dashed": ["M12 3a9 9 0 0 1 3 .5M18.5 5.5a9 9 0 0 1 2 3M21 12a9 9 0 0 1-.5 3M18.5 18.5a9 9 0 0 1-3 2M12 21a9 9 0 0 1-3-.5M5.5 18.5a9 9 0 0 1-2-3M3 12a9 9 0 0 1 .5-3M5.5 5.5a9 9 0 0 1 3-2"],
	};
	const SPARK = "M12 4.5c.7 5 2.5 6.8 7.5 7.5-5 .7-6.8 2.5-7.5 7.5-.7-5-2.5-6.8-7.5-7.5 5-.7 6.8-2.5 7.5-7.5z";

	const esc = (w) => frappe.utils.escape_html(w === null || w === undefined ? "" : String(w));

	function symbol(name, klasse) {
		const k = klasse ? ` class="${klasse}"` : "";
		if (name === "spark") return `<svg${k} viewBox="0 0 24 24" aria-hidden="true"><path d="${SPARK}" fill="currentColor"/></svg>`;
		const pfade = (PFADE[name] || PFADE.info).map((d) => `<path d="${d}"/>`).join("");
		return `<svg${k} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${pfade}</svg>`;
	}

	// Kapsel mit Zeichen wie in der Plattform: erfolg (Haken), fehler (Kreuz), warten (Uhr), aus (gestrichelt), warnung, info
	const TON_SYMBOL = { erfolg: "check-circle", fehler: "x-circle", warten: "clock", aus: "circle-dashed", warnung: "warning", info: "info", neutral: "circle-dashed" };
	function kapsel(text, ton) {
		ton = ton || "neutral";
		return `<span class="tcp-kapsel tcp-ton-${ton}">${symbol(TON_SYMBOL[ton] || "info", "tcp-kapsel-zeichen")}<span>${esc(text)}</span></span>`;
	}

	function knopf(text, { art = "zweit", symbol: s = null, aktion = "", klein = false, deaktiviert = false } = {}) {
		return `<button type="button" class="tcp-knopf tcp-knopf-${art}${klein ? " tcp-klein" : ""}" data-aktion="${esc(aktion)}"${deaktiviert ? " disabled" : ""}>${s ? symbol(s) : ""}<span>${esc(text)}</span></button>`;
	}

	function kopf({ symbol: s, titel, beschreibung, aktionen = "", zurueck = null }) {
		const z = zurueck ? `<a class="tcp-zurueck" href="${esc(zurueck.href)}">${esc(zurueck.text)}</a>` : "";
		return `<header class="tcp-kopf">${z}<div class="tcp-kopf-zeile"><div class="tcp-kopf-titel">${s ? `<span class="tcp-seitensymbol">${symbol(s)}</span>` : ""}<h1>${esc(titel)}</h1></div><div class="tcp-kopf-aktionen">${aktionen}</div></div>${beschreibung ? `<p class="tcp-beschreibung">${beschreibung}</p>` : ""}</header>`;
	}

	function kennzahlen(kacheln, beschriftung = "") {
		return `<div class="tcp-kennzahlen"${beschriftung ? ` role="group" aria-label="${esc(beschriftung)}"` : ""}>${kacheln
			.map((k) => {
				const filter = k.filter !== undefined;
				const tag = filter ? "button" : "div";
				return `<${tag} class="tcp-kennzahl${k.gedrueckt ? " tcp-gedrueckt" : ""}"${filter ? ` type="button" data-filter="${esc(k.filter)}" aria-pressed="${k.gedrueckt ? "true" : "false"}"` : ""}>
				<span class="tcp-kennzahl-titel">${esc(k.titel)}</span>${k.symbol ? `<span class="tcp-kennzahl-symbol tcp-ton-${k.ton || "info"}">${symbol(k.symbol)}</span>` : ""}
				<span class="tcp-kennzahl-wert${k.wert === undefined || k.wert === null ? " tcp-leer" : ""}">${k.wert === undefined || k.wert === null ? __("Keine Daten") : esc(k.wert)}</span>
				${(k.zusatz || []).map((z) => `<span class="tcp-kennzahl-zusatz">${esc(z)}</span>`).join("")}
			</${tag}>`;
			})
			.join("")}</div>`;
	}

	function karte({ symbol: s, titel, unter = "", aktion = "", inhalt = "", art = "bereich", id = "" }) {
		const symbolHtml = s ? `<span class="tcp-karte-symbol">${symbol(s)}</span>` : "";
		return `<section class="tcp-karte tcp-karte-${art}"${id ? ` data-karte="${esc(id)}"` : ""}>
			<div class="tcp-karte-kopf">${symbolHtml}<div class="tcp-karte-titelblock"><h2>${esc(titel)}</h2>${unter ? `<p>${unter}</p>` : ""}</div><div class="tcp-karte-aktion">${aktion}</div></div>
			<div class="tcp-karte-inhalt">${inhalt}</div></section>`;
	}

	function angaben(liste) {
		return `<div class="tcp-angaben">${liste
			.filter(Boolean)
			.map((a) => `<div class="tcp-angabe"><span class="tcp-angabe-name">${esc(a.name)}</span><span class="tcp-angabe-wert">${a.html !== undefined ? a.html : a.wert === null || a.wert === undefined || a.wert === "" ? "—" : esc(a.wert)}</span></div>`)
			.join("")}</div>`;
	}

	function hinweis(text, ton = "info") {
		const s = { info: "info", warnung: "warning", fehler: "x-circle", erfolg: "check-circle" }[ton] || "info";
		return `<div class="tcp-hinweis tcp-ton-${ton}">${symbol(s)}<div>${text}</div></div>`;
	}

	function reiter(eintraege, aktuell, beschriftung = "") {
		return `<nav class="tcp-reiter"${beschriftung ? ` aria-label="${esc(beschriftung)}"` : ""}>${eintraege
			.map((e) => `<a href="${esc(e.href)}" class="${e.id === aktuell ? "tcp-aktiv" : ""}"${e.id === aktuell ? ' aria-current="page"' : ""}>${esc(e.text)}</a>`)
			.join("")}</nav>`;
	}

	// Tabelle wie die Listen der Plattform: weiße Fläche, Kopfzeile, Zeilen mit „…“, Fußzeile mit Anzahl.
	// spalten: [{id, titel, breite, zahl, zelle(row) -> html}], optionen: {suche, suchtext, leer, einheit:[eins, mehr], seite, zeilenklick,
	// menue(row)->[{text, aktion, gefahr, deaktiviert}], werkzeuge, beschriftung (Name der Tabelle für Vorleseprogramme),
	// summe: {titel, zeile} Summenzeile unter der Tabelle; die Hauptspalte zeigt den Titel, die übrigen ihre Zelle der Summe}
	function tabelle(ziel, zeilen, spalten, optionen = {}) {
		const $ziel = $(ziel);
		let suche = "";
		let seite = 0;
		const proSeite = optionen.seite || 25;
		const zeichnen = () => {
			const treffer = suche && optionen.suche ? zeilen.filter((z) => optionen.suche(z, suche.toLocaleLowerCase("de"))) : zeilen;
			const anzahl = treffer.length;
			const seiten = Math.max(1, Math.ceil(anzahl / proSeite));
			if (seite >= seiten) seite = seiten - 1;
			const sichtbar = treffer.slice(seite * proSeite, (seite + 1) * proSeite);
			const einheit = optionen.einheit || [__("Eintrag"), __("Einträge")];
			const kopfzeile = spalten.map((s) => `<th${s.breite ? ` style="width:${s.breite}px"` : ""} class="${s.zahl ? "tcp-zahl" : ""}">${esc(s.titel)}</th>`).join("");
			const menue = optionen.menue ? "<th class='tcp-menue-spalte'></th>" : "";
			const koerper = sichtbar.length
				? sichtbar
						.map((z, i) => {
							const index = zeilen.indexOf(z);
							const zellen = spalten.map((s) => `<td class="${s.zahl ? "tcp-zahl" : ""}${s.haupt ? " tcp-haupt" : ""}">${s.zelle(z)}</td>`).join("");
							const m = optionen.menue ? `<td class="tcp-menue-spalte">${(optionen.menue(z) || []).length ? `<button type="button" class="tcp-mehr" data-zeile="${index}" aria-label="${__("Aktionen")}">${symbol("dots")}</button>` : ""}</td>` : "";
							return `<tr data-zeile="${index}"${optionen.zeilenklick ? ' class="tcp-klickbar"' : ""}>${zellen}${m}</tr>`;
						})
						.join("")
				: `<tr><td colspan="${spalten.length + (optionen.menue ? 1 : 0)}" class="tcp-leerzeile">${esc(suche ? __("Keine Treffer. Suche oder Filter ändern.") : optionen.leer || __("Keine Einträge."))}</td></tr>`;
			const blaettern = seiten > 1
				? `<span class="tcp-blaettern"><button type="button" data-seite="-1" ${seite === 0 ? "disabled" : ""}>‹</button>${seite + 1} / ${seiten}<button type="button" data-seite="1" ${seite >= seiten - 1 ? "disabled" : ""}>›</button></span>`
				: "";
			const name = optionen.beschriftung ? ` aria-label="${esc(optionen.beschriftung)}"` : "";
			const summe = optionen.summe && zeilen.length
				? `<tfoot><tr>${spalten.map((s) => `<td class="${s.zahl ? "tcp-zahl" : ""}${s.haupt ? " tcp-haupt" : ""}">${s.haupt ? esc(optionen.summe.titel) : s.zelle(optionen.summe.zeile)}</td>`).join("")}${optionen.menue ? "<td></td>" : ""}</tr></tfoot>`
				: "";
			$ziel.find(".tcp-tabelle-rahmen").html(`<table class="tcp-tabelle"${name}><thead><tr>${kopfzeile}${menue}</tr></thead><tbody>${koerper}</tbody>${summe}</table>
				<div class="tcp-tabelle-fuss"><span>${anzahl} ${esc(anzahl === 1 ? einheit[0] : einheit[1])}</span>${blaettern}</div>`);
		};
		const werkzeuge = optionen.suche || optionen.werkzeuge
			? `<div class="tcp-werkzeuge">${optionen.suche ? `<label class="tcp-suche">${symbol("search")}<input type="search" placeholder="${esc(optionen.suchtext || __("Suchen"))}"></label>` : ""}${optionen.werkzeuge || ""}</div>`
			: "";
		$ziel.off(); // erneut gezeichnete Tabelle: Klicks nicht doppelt binden
		$ziel.html(`${werkzeuge}<div class="tcp-tabelle-rahmen"></div>`);
		$ziel.find(".tcp-suche input").on("input", (e) => {
			suche = e.target.value.trim();
			seite = 0;
			zeichnen();
		});
		$ziel.on("click", "[data-seite]", (e) => {
			seite += Number($(e.currentTarget).data("seite"));
			zeichnen();
		});
		$ziel.on("click", ".tcp-mehr", (e) => {
			e.stopPropagation();
			const z = zeilen[Number($(e.currentTarget).data("zeile"))];
			menueOeffnen(e.currentTarget, optionen.menue(z));
		});
		if (optionen.zeilenklick) {
			$ziel.on("click", "tr.tcp-klickbar", (e) => {
				if ($(e.target).closest("button, a, input").length) return;
				optionen.zeilenklick(zeilen[Number($(e.currentTarget).data("zeile"))]);
			});
		}
		zeichnen();
	}

	function menueOeffnen(anker, eintraege) {
		$(".tcp-menue").remove();
		const $m = $(`<div class="tcp-menue" role="menu">${eintraege.map((e, i) => `<button type="button" role="menuitem" data-i="${i}" class="${e.gefahr ? "tcp-gefahr" : ""}"${e.deaktiviert ? " disabled" : ""}>${esc(e.text)}</button>`).join("")}</div>`);
		$("body").append($m);
		const r = anker.getBoundingClientRect();
		$m.css({ top: r.bottom + window.scrollY + 4, left: Math.max(8, r.right + window.scrollX - $m.outerWidth()) });
		$m.on("click", "button", (e) => {
			const eintrag = eintraege[Number($(e.currentTarget).data("i"))];
			$m.remove();
			eintrag.aktion();
		});
		setTimeout(() => $(document).one("click", () => $m.remove()), 0);
	}

	// Seite mit eigenem Aufbau im Desk: Frappe-Seitenkopf ausblenden, Inhalt in .tcp-seite
	function seite(wrapper, titel) {
		const page = frappe.ui.make_app_page({ parent: wrapper, title: titel, single_column: true });
		$(wrapper).addClass("tcp-wrapper");
		const $inhalt = $('<div class="tcp-seite"></div>').appendTo(page.main);
		return { page, $inhalt };
	}

	function laden($ziel) {
		$ziel.html(`<div class="tcp-laden">${__("Wird geladen …")}</div>`);
	}

	// Meldung des Servers aus der Ablehnung von frappe.call (dort kommt die jQuery-Anfrage an, nicht r.message).
	function servermeldung(e) {
		if (!e) return { text: "" };
		if (typeof e === "string") return { text: e };
		const r = e.responseJSON || e;
		let text = e.message || "";
		try {
			text = text || JSON.parse(r._server_messages || "[]")
				.map((m) => (typeof m === "string" ? JSON.parse(m) : m).message)
				.filter(Boolean)
				.join(" ");
		} catch (_) {
			// Meldung nicht lesbar: allgemeiner Text
		}
		return { text: $("<div>").html(text).text(), art: r.exc_type };
	}

	// Lesen beim Öffnen einer Seite: Fehler an Ort und Stelle statt als Dialog (Aufruf mit silent: true).
	function fehler($ziel, e, neu) {
		const m = servermeldung(e);
		const getrennt = m.art === "ProduktNichtVerbunden";
		const text = m.text || __("Das hat nicht geklappt.");
		const inhalt = getrennt ? `<strong>${esc(__("Produkt nicht verbunden"))}</strong><br>${esc(text)}` : esc(text);
		$ziel.html(hinweis(inhalt, getrennt ? "warnung" : "fehler") + (neu ? `<p>${knopf(__("Erneut versuchen"), { aktion: "neu" })}</p>` : ""));
		if (neu) $ziel.find('[data-aktion="neu"]').on("click", neu);
	}

	const zahl = (w) => (w === null || w === undefined ? "—" : Number(w).toLocaleString("de-DE"));
	const dollar = (mikro) => `${(Number(mikro || 0) / 1e6).toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} $`;
	const datum = (w) => (w ? frappe.datetime.str_to_user(String(w).slice(0, 10)) : "—");
	const zeitpunkt = (w) => {
		if (!w) return "—";
		const d = new Date(w);
		if (Number.isNaN(d.getTime())) return esc(w);
		return d.toLocaleString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Europe/Berlin" });
	};

	// Nach dem Speichern einer Maske: warten, bis der Auftrag im Produkt ist (höchstens 15 Sekunden), dann Meldung wie in
	// der Plattform oder den Fehler des Produkts zeigen und die Maske neu laden.
	function uebergabeAbwarten(frm, meldung) {
		let versuche = 0;
		const fragen = () =>
			frappe.db.get_value(frm.doctype, frm.doctype, ["uebergabe", "letzter_fehler"]).then((r) => {
				const stand = r.message || {};
				if (stand.uebergabe === "Wird übergeben" && versuche++ < 15) {
					setTimeout(fragen, 1000);
					return;
				}
				if (stand.uebergabe === "Fehler") frappe.msgprint({ title: __("Nicht ausgeführt"), message: esc(stand.letzter_fehler), indicator: "red" });
				else if (meldung && stand.uebergabe !== "Wird übergeben") frappe.show_alert({ message: meldung, indicator: "green" });
				if (stand.uebergabe !== "Wird übergeben" && !frm.is_dirty()) frm.reload_doc();
			});
		setTimeout(fragen, 500);
	}

	window.tcp = { uebergabeAbwarten, esc, symbol, kapsel, knopf, kopf, kennzahlen, karte, angaben, hinweis, reiter, tabelle, menueOeffnen, seite, laden, fehler, zahl, dollar, datum, zeitpunkt };
})();
