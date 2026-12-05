app_name = "tc_backoffice"
app_title = "Träger Complete"
app_publisher = "Träger Complete"
app_description = "Backoffice Träger Complete: eigene Erweiterungen"
app_email = "noreply@traeger-complete.de"
app_license = "mit"

required_apps = ["frappe/erpnext"]

# Eigene Kachel auf dem Schreibtisch („Apps“), wie CRM und Helpdesk; führt in den Workspace „Träger Complete“.
add_to_apps_screen = [
	{
		"name": "tc_backoffice",
		"logo": "/assets/tc_backoffice/images/marke/app-symbol.svg",
		"title": "Träger Complete",
		"route": "/desk/traeger-complete",
	}
]

doc_events = {
	# BO-03: Debitorennummer für DATEV beim Anlegen und Speichern eines Kunden
	"Customer": {
		"validate": "tc_backoffice.einrichtung.debitoren.vergeben",
		# BO-05: HD-Kunde zu jedem Kunden
		"on_update": "tc_backoffice.support.kunde_abgleichen",
		# BO-09: Stand des Mandanten beim Öffnen auffrischen
		"onload": "tc_backoffice.abgleich.kunde_geoeffnet",
	},
	# BO-05: Vertrieb in Frappe CRM, Kontakte im Helpdesk
	"CRM Lead": {
		"before_insert": "tc_backoffice.vertrieb.lead_vor_anlage",
		"validate": "tc_backoffice.vertrieb.lead_pruefen",
		"after_insert": "tc_backoffice.vertrieb.lead_nach_anlage",
		"on_update": "tc_backoffice.vertrieb.lead_geaendert",
	},
	"CRM Deal": {
		"validate": "tc_backoffice.vertrieb.deal_pruefen",
		"on_update": "tc_backoffice.vertrieb.deal_geaendert",
	},
	"Contact": {"validate": "tc_backoffice.support.kontakt_abgleichen"},
	# BO-17: Die Automatik bucht nie; Eingangsrechnungen aus Belegen nur nach Prüfung.
	"*": {"before_submit": "tc_backoffice.bank_belege.freigabe.nie_automatisch_buchen"},
	"Purchase Invoice": {
		"before_submit": "tc_backoffice.bank_belege.freigabe.eingangsrechnung_freigeben",
		"on_submit": "tc_backoffice.bank_belege.freigabe.eingangsrechnung_gebucht",
		"on_cancel": "tc_backoffice.bank_belege.freigabe.eingangsrechnung_storniert",
	},
	"Bank Transaction": {"on_submit": "tc_backoffice.bank_belege.zuordnung.nach_einreichen"},
	"TC Beleg": {"after_insert": "tc_backoffice.bank_belege.zuordnung.beleg_verknuepfen"},
	# BO-19: Checklisten und Frappe-Konto beim Ein- und Austritt
	"Employee": {"on_update": "tc_backoffice.team.mitarbeiter_gespeichert"},
}

# BO-17
doctype_js = {"Bank Transaction": "public/js/bank_transaction.js"}

scheduler_events = {
	"cron": {
		# BO-08: fällige Aufträge an das Produkt
		"* * * * *": ["tc_backoffice.produkt.auftraege_abarbeiten"],
		# BO-09: Abgleich aller Mandanten
		"*/5 * * * *": ["tc_backoffice.abgleich.abgleichen"],
		# BO-19: kurz nach Mitternacht Konten zum Eintritt anlegen und zum Austritt sperren
		"5 0 * * *": ["tc_backoffice.team.taeglich"],
	},
	"daily": ["tc_backoffice.abgleich.tagesstand"],
	# BO-17: Umsätze und Belege von Revolut
	"hourly": ["tc_backoffice.bank_belege.revolut.abrufen"],
}
