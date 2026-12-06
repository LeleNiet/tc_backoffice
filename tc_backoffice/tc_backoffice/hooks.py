app_name = "tc_backoffice"
app_title = "App Control"
app_publisher = "Träger Complete"
app_description = "Backoffice Träger Complete: eigene Erweiterungen"
app_email = "noreply@traeger-complete.de"
app_license = "mit"

required_apps = ["frappe/erpnext"]

# Eigene Kachel auf dem Schreibtisch („Apps“), wie CRM und Helpdesk; führt in den Workspace „App Control“.
# Die eigene App heißt „App Control“; Marke und Firmenname bleiben „Träger Complete“.
add_to_apps_screen = [
	{
		"name": "tc_backoffice",
		"logo": "/assets/tc_backoffice/images/marke/app-kachel.svg",
		"title": "App Control",
		"route": "/desk/traeger-complete",
	}
]

# Kopfzeile: Suche mittig neben dem breiten Logo, heller Schriftzug im Dunkelmodus
def _mit_stand(datei: str) -> str:
	"""Pfad mit Prüfsumme des Inhalts: Browser laden eine geänderte Datei sofort neu statt aus dem Zwischenspeicher."""
	import hashlib
	import os

	art = "js" if datei.endswith(".js") else "css"
	pfad = os.path.join(os.path.dirname(__file__), "public", art, datei)
	try:
		with open(pfad, "rb") as f:
			stand = hashlib.md5(f.read(), usedforsecurity=False).hexdigest()[:10]
	except OSError:
		return f"/assets/tc_backoffice/{art}/{datei}"
	return f"/assets/tc_backoffice/{art}/{datei}?v={stand}"


app_include_css = [_mit_stand("kopfzeile.css"), _mit_stand("app_control.css"), _mit_stand("plattform.css")]
# Seiten der Plattform-Steuerung (Nutzung, KI mit Übersicht, Einstellungen, Meldungen, Rückmeldungen)
# farbschema.js: Die Wahl Hell/Dunkel im Desk gilt auch für CRM, Helpdesk und Lernen
app_include_js = [_mit_stand("plattform_ui.js"), _mit_stand("farbschema.js")]

# Kachelnamen und -symbole der übrigen Apps (einrichtung/oberflaeche.py)
extend_bootinfo = "tc_backoffice.einrichtung.oberflaeche.kacheln"

# Nicht benötigte Bereiche nach jeder Aktualisierung wieder aus der Leiste links ausblenden
after_migrate = [
	"tc_backoffice.einrichtung.navigation.einrichten",
	# BO-19: Eintrag „Ein- und Austritt“ in der Leiste von Personalwesen
	"tc_backoffice.einrichtung.team.personalwesen",
	# Startseite von App Control aus den Dateien (einrichtung/startseite/), damit entfernte Seiten auch dort verschwinden
	"tc_backoffice.einrichtung.oberflaeche.startseite",
	# Ohne die englische Einführung von Helpdesk, auch für Konten von vor der Einrichtung
	"tc_backoffice.einrichtung.apps.hd_einfuehrung_alle",
]

# Vertrieb liest Rechnungen, Zahlungen und Mahnungen nur eigener Kunden (eigene_kunden.py)
permission_query_conditions = {
	"Sales Invoice": "tc_backoffice.eigene_kunden.rechnung_bedingung",
	"Payment Entry": "tc_backoffice.eigene_kunden.zahlung_bedingung",
	"Dunning": "tc_backoffice.eigene_kunden.mahnung_bedingung",
}
has_permission = {
	"Sales Invoice": "tc_backoffice.eigene_kunden.darf",
	"Payment Entry": "tc_backoffice.eigene_kunden.darf",
	"Dunning": "tc_backoffice.eigene_kunden.darf",
}

doc_events = {
	# BO-03: Debitorennummer für DATEV beim Anlegen und Speichern eines Kunden
	# BO-06: Rechnungsformat und Zahlungsweg (nach der Debitorennummer, sie ist die Käuferreferenz)
	"Customer": {
		# Nummernkreise: zufällige Kundennummer vor der Benennung KD-<Nummer>
		"before_insert": "tc_backoffice.nummern.kunde_vor_anlage",
		"validate": [
			"tc_backoffice.einrichtung.debitoren.vergeben",
			"tc_backoffice.rechnung.formate.kunde_pruefen",
			"tc_backoffice.rechnung.zahlung.kunde_zahlungsweg",
			# Smart je Träger: Modell nur aus der Liste des Produkts
			"tc_backoffice.plattform.kunde_pruefen",
		],
		"on_update": [
			# BO-05: HD-Kunde zu jedem Kunden
			"tc_backoffice.support.kunde_abgleichen",
			# Smart je Träger ans Produkt
			"tc_backoffice.plattform.kunde_gespeichert",
		],
		# BO-09: Stand des Mandanten beim Öffnen auffrischen
		"onload": "tc_backoffice.abgleich.kunde_geoeffnet",
	},
	# BO-06: IBAN und Gläubiger-ID prüfen, Bankverbindung in das Bankkonto der Firma übernehmen
	"TC Einstellungen": {
		"validate": "tc_backoffice.rechnung.zahlung.einstellungen_pruefen",
		"on_update": "tc_backoffice.rechnung.zahlung.einstellungen_uebernehmen",
	},
	# BO-05: Vertrieb in Frappe CRM, Kontakte im Helpdesk
	# Pipeline im CRM: Spalten sind die eigenen Stufen in ihren Farben
	"CRM View Settings": {"before_save": "tc_backoffice.vertrieb.ansicht_vor_speichern"},
	"CRM Lead": {
		"before_insert": "tc_backoffice.vertrieb.lead_vor_anlage",
		"validate": "tc_backoffice.vertrieb.lead_pruefen",
		"after_insert": "tc_backoffice.vertrieb.lead_nach_anlage",
		"on_update": "tc_backoffice.vertrieb.lead_geaendert",
	},
	"CRM Deal": {
		# BO-14: „Gewonnen“ nur mit Unterschrift, Vertrag in der Stufe „Vertrag“ verschicken
		"validate": ["tc_backoffice.vertrieb.deal_pruefen", "tc_backoffice.vertrag.deal_pruefen"],
		"on_update": ["tc_backoffice.vertrieb.deal_geaendert", "tc_backoffice.vertrag.deal_geaendert"],
	},
	"Contact": {"validate": "tc_backoffice.support.kontakt_abgleichen"},
	# Bundesland deutscher Anschriften aus der Postleitzahl
	"Address": {"validate": "tc_backoffice.bundesland.anschrift_vor_pruefung"},
	# BO-07: Abo-Modul fest eingestellt, Kündigung nur über die eigene App
	"Subscription": {
		"before_insert": "tc_backoffice.abo.vor_anlage",
		"before_validate": "tc_backoffice.abo.vor_pruefung",
		"validate": "tc_backoffice.abo.pruefen",
		"on_update": [
			"tc_backoffice.abo.nach_speichern",
			# BO-10: Laufzeitende ans Produkt
			"tc_backoffice.wechsel.abo_geaendert",
		],
	},
	"Subscription Settings": {"validate": "tc_backoffice.abo.abo_einstellungen_pruefen"},
	# BO-06: Lastschrift und Einzugstag vor der Prüfung der E-Rechnung festhalten; die E-Rechnung über
	# den öffentlichen Hook der App eu_einvoice ergänzen
	"Sales Invoice": {
		# Nummernkreise: Entwurf mit vorläufiger Nummer, RE/RK erst beim Buchen
		"before_insert": ["tc_backoffice.abo.rechnung_vor_anlage", "tc_backoffice.nummern.rechnung_vor_anlage"],
		"before_validate": [
			"tc_backoffice.abo.rechnung_vor_pruefung",
			"tc_backoffice.rechnung.zahlung.rechnung_zahlungsweg",
			# BO-12: Ansprechpartner der Firma, Fälligkeit nach der Zahlungsbedingung des Kunden
			"tc_backoffice.abrechnung.rechnung_vorbereiten",
		],
		# Rechnungskorrektur ab der Schwelle nur durch die Geschäftsführung (vor der Vergabe der Nummer)
		"before_submit": [
			"tc_backoffice.abo.rechnung_vor_buchung",
			"tc_backoffice.gutschrift.vor_buchung",
			"tc_backoffice.nummern.endgueltige_nummer",
		],
		# BO-24: gebuchte Rechnung als PDF ans Produkt
		"on_submit": "tc_backoffice.rechnungsablage.rechnung_gebucht",
		"after_einvoice_generation": "tc_backoffice.rechnung.zahlung.einvoice_ergaenzen",
	},
	# BO-10: Zahlung hebt Zahlungsverzug auf
	# BO-15: danach offene Vorschläge „nur lesen“ erledigen
	"Payment Entry": {"on_submit": ["tc_backoffice.wechsel.zahlung_gebucht", "tc_backoffice.mahnung.zahlung_gebucht"]},
	# BO-17: Die Automatik bucht nie; Eingangsrechnungen aus Belegen nur nach Prüfung.
	"*": {"before_submit": "tc_backoffice.bank_belege.freigabe.nie_automatisch_buchen"},
	"Purchase Invoice": {
		"before_submit": "tc_backoffice.bank_belege.freigabe.eingangsrechnung_freigeben",
		"on_submit": "tc_backoffice.bank_belege.freigabe.eingangsrechnung_gebucht",
		"on_cancel": "tc_backoffice.bank_belege.freigabe.eingangsrechnung_storniert",
	},
	"Bank Transaction": {"on_submit": "tc_backoffice.bank_belege.zuordnung.nach_einreichen"},
	"TC Beleg": {"after_insert": "tc_backoffice.bank_belege.zuordnung.beleg_verknuepfen"},
	# Eingangsrechnungen per E-Mail an rechnungen@ werden Belege (Schalter, ab Werk aus)
	"Communication": {"after_insert": "tc_backoffice.bank_belege.mail.mail_eingegangen"},
	# BO-19: Checklisten und Frappe-Konto beim Ein- und Austritt
	"Employee": {"on_update": "tc_backoffice.team.mitarbeiter_gespeichert"},
	# Neue Konten ohne die englische Einführung „Getting started“ von Helpdesk
	"User": {"before_insert": "tc_backoffice.einrichtung.apps.hd_einfuehrung_aus"},
}

# BO-07: Standard-Knöpfe „Kündigen“ und „Neu starten“ am Abo ausblenden, eigener Knopf „Kündigen“
# BO-17: Bank Transaction
doctype_js = {
	"Subscription": "public/js/abo.js",
	"Bank Transaction": "public/js/bank_transaction.js",
	# BO-19: Knöpfe zu den Checklisten Ein- und Austritt am Mitarbeiter
	"Employee": "public/js/mitarbeiter.js",
}

scheduler_events = {
	"cron": {
		# BO-08: fällige Aufträge an das Produkt
		"* * * * *": ["tc_backoffice.produkt.auftraege_abarbeiten"],
		# BO-09: Abgleich aller Mandanten
		"*/5 * * * *": ["tc_backoffice.abgleich.abgleichen"],
		# BO-19: kurz nach Mitternacht Konten zum Eintritt anlegen und zum Austritt sperren
		"5 0 * * *": ["tc_backoffice.team.taeglich"],
		# BO-14: Erinnerung an die Unterschrift, täglich um 9 Uhr Serverzeit
		"0 9 * * *": ["tc_backoffice.vertrag.erinnern"],
	},
	"daily": [
		# Lohnbericht des Vormonats an den Steuerberater (Schalter, ab Werk aus)
		"tc_backoffice.lohnbericht.taeglich",
		# Nummernkreise: zufällige Startwerte, ab Dezember auch für das nächste Jahr
		"tc_backoffice.nummern.startwerte_setzen",
		# BO-09: einmal am Tag alle Mandanten lesen, nicht nur die geänderten
		"tc_backoffice.abgleich.vollabgleich",
		"tc_backoffice.abgleich.tagesstand",
		# BO-07: Jahresverträge verlängern oder in den Monatsvertrag wechseln
		"tc_backoffice.abo.jahresvertraege_verlaengern",
		# BO-10: nach dem Vertragsende nur lesen
		"tc_backoffice.wechsel.vertragsende_pruefen",
		# BO-11: ab dem 2. Werktag Verbrauchszeilen an die Entwürfe des Vormonats
		"tc_backoffice.abrechnung.monatslauf",
		# BO-24: Rechnungen, die noch nicht im Produkt liegen
		"tc_backoffice.rechnungsablage.nachholen",
		# BO-15: Zahlungserinnerung, 1. und 2. Mahnung, danach Vorschlag „nur lesen“
		"tc_backoffice.mahnung.mahnlauf",
	],
	"hourly": [
		# BO-17: Umsätze und Belege von Revolut
		"tc_backoffice.bank_belege.revolut.abrufen",
		# BO-10: Laufzeitende am Abo und im Produkt gleich halten
		"tc_backoffice.wechsel.laufzeiten_abgleichen",
		# BO-16: Stand der Lastschriften bei Revolut nachlesen, fällige Einzüge auslösen
		"tc_backoffice.lastschrift.stuendlich",
		# Pakete und Smart: Stand aus dem Produkt (Änderungen über den Notweg der Plattform)
		"tc_backoffice.plattform.stuendlich",
	],
}

# BO-06: Zahlungsblock und GiroCode für die Druckvorlage „TC Rechnung“
jinja = {
	"methods": [
		"tc_backoffice.rechnung.zahlung.zahlungsangaben",
	],
}
